#!/usr/bin/env python3
"""Plan or restore local project dependencies, without cloning or publishing."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass, field

SKIP = {
    ".git", "node_modules", "vendor", "venv", "env", "dist", "build", "target",
    "out", "coverage", "docs", "documentation", "examples", "fixtures", "tests",
    "backups", "backup", "archive", "archives", "logs", "cache", "artifacts",
}
LOCK_NAMES = {"uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "package-lock.json",
              "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb"}
PYTHON_REQUIREMENTS = ("requirements.txt", "requirements-dev.txt")


@dataclass
class Job:
    path: str
    ecosystem: str
    status: str
    reason: str
    commands: list[list[str]] = field(default_factory=list)
    results: list[int] = field(default_factory=list)


def safe_dirs(path: Path, names: list[str]) -> list[str]:
    result = []
    for name in sorted(names):
        p = path / name
        if name.startswith(".") or name.lower() in SKIP:
            continue
        if p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction()):
            continue
        result.append(name)
    return result


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def local_file(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def discover(root: Path, allow_unlocked: bool = False, allow_scripts: bool = False) -> list[Job]:
    jobs: list[Job] = []
    py_workspaces: list[Path] = []
    js_workspaces: list[Path] = []
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        p = Path(dirpath)
        dirs[:] = safe_dirs(p, dirs)
        present = {n for n in files if local_file(p / n)}
        is_py_member = any(p != a and p.is_relative_to(a) for a in py_workspaces)
        is_js_member = any(p != a and p.is_relative_to(a) for a in js_workspaces)
        if "pyproject.toml" in present and not is_py_member:
            venv = p / ".venv"
            if venv.is_symlink() or (hasattr(venv, "is_junction") and venv.is_junction()):
                jobs.append(Job(str(p), "python", "manual", "Refusing linked .venv"))
                continue
            try:
                data = tomllib.loads((p / "pyproject.toml").read_text(encoding="utf-8"))
                uv_config = data.get("tool", {}).get("uv", {})
                if "workspace" in uv_config:
                    # Conservative: don't independently mutate nested environments.
                    py_workspaces.append(p)
                project = data.get("project")
                competing = sorted(present & {"poetry.lock", "pdm.lock", "Pipfile.lock"})
                if "uv.lock" in present and not competing:
                    jobs.append(Job(str(p), "python/uv", "ready", "uv.lock", [["uv", "sync", "--locked"]]))
                elif competing:
                    jobs.append(Job(str(p), "python", "manual", "Use repository-specific lock manager: " + ", ".join(competing)))
                elif "poetry" in data.get("tool", {}) or "pdm" in data.get("tool", {}):
                    jobs.append(Job(str(p), "python", "manual", "Repository declares another package manager"))
                elif project is not None and allow_unlocked:
                    jobs.append(Job(str(p), "python/uv", "ready", "Explicit unlocked resolution; creates uv.lock", [["uv", "sync"]]))
                elif project is not None:
                    jobs.append(Job(str(p), "python/uv", "manual", "No uv.lock; use --allow-unlocked only after review"))
                elif "requirements.txt" in present:
                    jobs.extend(requirements_jobs(p, present, allow_unlocked))
                else:
                    jobs.append(Job(str(p), "python", "manual", "Tooling-only pyproject or unsupported packaging"))
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                jobs.append(Job(str(p), "python", "manual", f"Invalid metadata: {exc}"))
        elif not is_py_member and any(n in present for n in PYTHON_REQUIREMENTS):
            jobs.extend(requirements_jobs(p, present, allow_unlocked))

        if "package.json" in present and not is_js_member:
            modules = p / "node_modules"
            if modules.is_symlink() or (hasattr(modules, "is_junction") and modules.is_junction()):
                jobs.append(Job(str(p), "javascript", "manual", "Refusing linked node_modules"))
                continue
            try:
                data = read_json(p / "package.json")
                declared = data.get("packageManager", "")
                if not isinstance(declared, str):
                    raise ValueError("packageManager must be a string")
                manager = declared.partition("@")[0]
                locks = present & {"package-lock.json","npm-shrinkwrap.json","pnpm-lock.yaml","yarn.lock","bun.lock","bun.lockb"}
                if data.get("workspaces") or "pnpm-workspace.yaml" in present:
                    js_workspaces.append(p)
                kinds = set()
                if locks & {"package-lock.json", "npm-shrinkwrap.json"}: kinds.add("npm")
                if "pnpm-lock.yaml" in locks: kinds.add("pnpm")
                if "yarn.lock" in locks: kinds.add("yarn")
                if locks & {"bun.lock", "bun.lockb"}: kinds.add("bun")
                if len(kinds) > 1 or (manager and kinds and manager not in kinds):
                    jobs.append(Job(str(p), "javascript", "manual", "Conflicting manager or lockfiles"))
                    continue
                effective = next(iter(kinds), manager or "npm")
                flags = [] if allow_scripts else ["--ignore-scripts"]
                if effective not in {"npm", "pnpm"}:
                    jobs.append(Job(str(p), "javascript", "manual", f"Unsupported manager: {effective}"))
                elif not kinds and not allow_unlocked:
                    jobs.append(Job(str(p), f"javascript/{effective}", "manual", "Missing lockfile; unlocked resolution disabled"))
                else:
                    # pnpm packageManager versions are honored explicitly via npx; no fallback to latest.
                    if effective == "pnpm" and declared:
                        import re
                        m = re.fullmatch(r"pnpm@(\d+\.\d+\.\d+)(?:\+sha(?:224|256|384|512)\.[0-9a-fA-F]+)?", declared)
                        if m is None:
                            jobs.append(Job(str(p), "javascript/pnpm", "manual", "Non-exact or unsupported pnpm packageManager declaration"))
                            continue
                        command = ["npx", "--yes", f"pnpm@{m.group(1)}"]
                    else:
                        command = [effective]
                    if effective == "pnpm":
                        command += ["install"] + (["--frozen-lockfile"] if kinds else ["--no-frozen-lockfile"])
                    else:
                        command += ["ci" if kinds else "install"]
                    jobs.append(Job(str(p), f"javascript/{effective}", "ready", "Lockfile" if kinds else "Explicit unlocked resolution", [command + flags]))
            except (ValueError, OSError, TypeError, AttributeError) as exc:
                jobs.append(Job(str(p), "javascript", "manual", f"Invalid metadata: {exc}"))

        if "Cargo.toml" in present and "Cargo.lock" in present:
            # Fetch only, not build; rust-toolchain selects toolchain.
            jobs.append(Job(str(p), "rust/cargo", "ready", "Cargo.lock (fetch only)", [["cargo", "fetch", "--locked"]]))
        elif "Cargo.toml" in present:
            jobs.append(Job(str(p), "rust/cargo", "manual", "No Cargo.lock; use the repository's own build instructions"))
    return jobs


def requirements_jobs(p: Path, present: set[str], allow_unlocked: bool) -> list[Job]:
    names = [n for n in PYTHON_REQUIREMENTS if n in present]
    if not allow_unlocked:
        return [Job(str(p), "python/requirements", "manual", "Requirements may not be fully locked; review and use --allow-unlocked")]
    env_python = str(p / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    args = ["uv", "pip", "install", "--python", env_python]
    for name in names:
        args += ["-r", name]
    venv = p / ".venv"
    if venv.is_symlink() or (hasattr(venv, "is_junction") and venv.is_junction()):
        return [Job(str(p), "python/requirements", "manual", "Refusing linked .venv")]
    commands = []
    if not Path(env_python).is_file():
        commands.append(["uv", "venv", "--python", "3.12", ".venv"])
    commands.extend([args, ["uv", "pip", "check", "--python", env_python]])
    return [Job(str(p), "python/requirements", "ready", "Explicit unlocked requirements; default 3.12 if new venv", commands)]


def run_job(job: Job) -> None:
    if job.status != "ready":
        return
    for command in job.commands:
        executable = shutil.which(command[0] + ".cmd") if os.name == "nt" and command[0] in {"npm", "npx", "pnpm"} else shutil.which(command[0])
        if not executable:
            job.status = "failed"
            job.reason += f"; missing {command[0]}"
            job.results.append(127)
            return
        print(f"\n[{job.path}] {subprocess.list2cmdline(command)}", flush=True)
        try:
            completed = subprocess.run([executable, *command[1:]], cwd=job.path, check=False, timeout=3600)
            code = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(exc, file=sys.stderr)
            code = 1
        job.results.append(code)
        if code:
            job.status = "failed"
            return
    job.status = "completed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--apply", action="store_true", help="Execute ready jobs; default is plan only")
    parser.add_argument("--allow-unlocked", action="store_true", help="Permit resolution and lock creation")
    parser.add_argument("--allow-scripts", action="store_true", help="Allow JavaScript installation lifecycle scripts (trusted projects only)")
    parser.add_argument("--report", type=Path, help="Write a new JSON report; never overwrites")
    ns = parser.parse_args(argv)
    root = ns.root.resolve()
    if not root.is_dir() or root == Path(root.anchor):
        parser.error("Choose an existing project/folder, not the filesystem root")
    if ns.report and ns.report.exists():
        parser.error("Report already exists; use a new filename")
    jobs = discover(root, ns.allow_unlocked, ns.allow_scripts)
    for job in jobs:
        print(f"{job.status:10} {job.ecosystem:20} {job.path} -- {job.reason}")
        for command in job.commands:
            print("  " + subprocess.list2cmdline(command))
    if ns.apply:
        for job in jobs:
            run_job(job)
    counts = {s: sum(j.status == s for j in jobs) for s in ("ready", "manual", "completed", "failed")}
    report = {"schema_version": 1, "root": str(root), "mode": "apply" if ns.apply else "plan",
              "allow_unlocked": ns.allow_unlocked, "allow_scripts": ns.allow_scripts,
              "counts": counts, "jobs": [asdict(j) for j in jobs]}
    print("\nSummary:", counts)
    if ns.report:
        ns.report.parent.mkdir(parents=True, exist_ok=True)
        with ns.report.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    if not ns.apply:
        return 0
    return 1 if counts["failed"] else 2 if counts["manual"] or not jobs else 0


if __name__ == "__main__":
    raise SystemExit(main())
