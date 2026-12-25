#!/usr/bin/env python3
"""Plan or restore local project dependencies, without cloning or publishing."""
from __future__ import annotations

import argparse
import hashlib
import re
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
    id: str = ""
    platform: str = "any"
    audit: dict = field(default_factory=dict)


REFERENCE_NAMES = {"_references", "references"}
ARCHIVE_PATTERN = re.compile(r"(?:^|[-_. ])(?:backups?|archives?|archived)(?:$|[-_. 0-9])", re.I)
POLICY_NAME = ".koa-dependency-pack.json"
HOST = "windows" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else "macos" if sys.platform == "darwin" else sys.platform


def safe_dirs(path: Path, names: list[str], include_references: bool = False) -> list[str]:
    result = []
    for name in sorted(names):
        p = path / name
        if name.startswith(".") or name.lower() in SKIP or ARCHIVE_PATTERN.search(name):
            continue
        if not include_references and name.casefold() in REFERENCE_NAMES:
            continue
        if p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction()):
            continue
        result.append(name)
    return result


def job_id(root: Path, path: Path, ecosystem: str) -> str:
    relative = path.resolve().relative_to(root.resolve()).as_posix()
    if os.name == "nt":
        relative = relative.casefold()
    return hashlib.sha256((relative + "\0" + ecosystem).encode("utf-8")).hexdigest()[:24]


def policy_at(path: Path, inherited: str) -> str:
    """Explicit per-directory platform policy, inherited by nested projects."""
    f = path / POLICY_NAME
    if not f.exists() and not f.is_symlink():
        return inherited
    if not local_file(f):
        return "invalid"
    try:
        platform = read_json(f).get("platform", "any")
        if platform not in ("any", "windows", "linux", "macos"):
            return "invalid"
        if inherited == "invalid" or (inherited != "any" and platform not in ("any", inherited)):
            return "invalid"
        return inherited if platform == "any" else platform
    except (OSError, ValueError, TypeError):
        return "invalid"


def npm_platform(path: Path, host: str) -> tuple[str, bool]:
    data = read_json(path / "package.json")
    platforms = data.get("os", [])
    if not isinstance(platforms, list) or any(not isinstance(x, str) for x in platforms):
        return "invalid npm os", False
    positives = [x for x in platforms if not x.startswith("!")]
    negatives = [x[1:] for x in platforms if x.startswith("!")]
    node_host = {"windows": "win32", "macos": "darwin"}.get(host, host)
    allowed = ("any" not in negatives and node_host not in negatives
               and (not positives or "any" in positives or node_host in positives))
    return ", ".join(platforms) or "any", allowed


def uv_platform(path: Path, host: str) -> tuple[str, bool]:
    """Recognize simple explicit uv environments; leave complex markers to uv."""
    data = tomllib.loads((path / "pyproject.toml").read_text(encoding="utf-8"))
    environments = data.get("tool", {}).get("uv", {}).get("environments", [])
    if not isinstance(environments, list) or not environments:
        return "any", True
    allowed = set()
    mapping = {
        ("sys_platform", "win32"): "windows", ("sys_platform", "linux"): "linux",
        ("sys_platform", "darwin"): "macos", ("platform_system", "windows"): "windows",
        ("platform_system", "linux"): "linux", ("platform_system", "darwin"): "macos",
    }
    for marker in environments:
        match = re.fullmatch(r"""(sys_platform|platform_system)\s*==\s*['"]([A-Za-z0-9_]+)['"]""", marker.strip()) if isinstance(marker, str) else None
        if not match or (match[1], match[2].casefold()) not in mapping:
            return "complex uv markers (resolved by uv)", True
        allowed.add(mapping[(match[1], match[2].casefold())])
    return ", ".join(sorted(allowed)), host in allowed


def cargo_workspace_members(path: Path, workspace: dict, include_references: bool = False) -> set[Path]:
    """Resolve explicit Cargo workspace member globs; reject out-of-tree paths."""
    def paths(patterns, require_match=False):
        if not isinstance(patterns, list) or any(not isinstance(x, str) for x in patterns):
            raise ValueError("Workspace members/exclude must be lists of strings")
        found = set()
        for pattern in patterns:
            candidate = Path(pattern)
            if (not pattern or candidate.is_absolute() or candidate.drive or ".." in candidate.parts
                    or "\\" in pattern):
                raise ValueError("Workspace membership escapes the project directory")
            matches = [path] if pattern in (".", "./") else list(path.glob(pattern))
            if require_match and not matches:
                raise ValueError(f"Workspace member pattern has no match: {pattern}")
            found.update(matches)
        return found
    result = set()
    for member in paths(workspace.get("members", []), require_match=True) - paths(workspace.get("exclude", [])):
        resolved = member.resolve()
        if not resolved.is_relative_to(path.resolve()) or not member.is_dir():
            raise ValueError("Workspace member is not a local directory")
        # Never use a linked directory or excluded backup/reference to resolve a workspace.
        parent = path
        for part in member.relative_to(path).parts:
            if part not in safe_dirs(parent, [part], include_references):
                raise ValueError("Workspace includes a linked or excluded directory")
            parent /= part
        result.add(resolved)
    return result

def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def local_file(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def discover(root: Path, allow_unlocked: bool = False, allow_scripts: bool = False,
             include_references: bool = False, host: str | None = None) -> list[Job]:
    root = root.resolve()
    host = host or HOST
    jobs: list[Job] = []
    platform_rules: dict[Path, str] = {}
    cargo_members: set[Path] = set()
    cargo_roots: set[Path] = set()
    py_workspaces: list[Path] = []
    js_workspaces: list[Path] = []
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        p = Path(dirpath)
        dirs[:] = safe_dirs(p, dirs, include_references)
        platform_rules[p] = policy_at(p, platform_rules.get(p.parent, "any"))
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

        if "Cargo.toml" in present and p.resolve() not in cargo_members:
            try:
                cargo_data = tomllib.loads((p / "Cargo.toml").read_text(encoding="utf-8"))
                workspace = cargo_data.get("workspace")
                package = cargo_data.get("package")
                if workspace is None and not isinstance(package, dict):
                    raise ValueError("Manifest declares neither package nor workspace")
                if isinstance(package, dict) and package.get("workspace") and workspace is None:
                    owner = (p / package["workspace"]).resolve()
                    if owner in cargo_roots:
                        continue  # Explicit package.workspace points at an already planned workspace.
                    raise ValueError("Select the declared Cargo workspace root instead of this member")
                if workspace is not None:
                    if not isinstance(workspace, dict):
                        raise ValueError("Invalid Cargo workspace table")
                    cargo_roots.add(p.resolve())
                    members = cargo_workspace_members(p, workspace, include_references)
                    cargo_members.update(members)
                    # Suppress member jobs even if the workspace contains an invalid manifest.
                    for member in sorted(members):
                        manifest = member / "Cargo.toml"
                        if not local_file(manifest):
                            raise ValueError(f"Missing member manifest: {member.relative_to(p)}")
                        try:
                            tomllib.loads(manifest.read_text(encoding="utf-8"))
                        except (OSError, ValueError) as exc:
                            raise ValueError(f"Invalid member manifest {member.relative_to(p)}: {exc}") from exc
                if "Cargo.lock" in present:
                    jobs.append(Job(str(p), "rust/cargo", "ready", "Cargo.lock (workspace fetch only)", [["cargo", "fetch", "--locked"]]))
                else:
                    jobs.append(Job(str(p), "rust/cargo", "manual", "No Cargo.lock; use the repository's own build instructions"))
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                jobs.append(Job(str(p), "rust/cargo", "manual", f"Invalid Cargo manifest/workspace: {exc}"))

    for job in jobs:
        path = Path(job.path)
        job.id = job_id(root, path, job.ecosystem)
        rule = platform_rules[path]
        job.platform = rule
        if rule == "invalid" or rule not in ("any", host):
            job.status = "manual"
            job.reason = f"Platform policy: {rule}; current host: {host}. " + job.reason
            job.commands = []
        elif job.ecosystem.startswith("javascript") and (path / "package.json").is_file():
            try:
                npm_os, allowed = npm_platform(path, host)
                if npm_os != "any":
                    job.platform = npm_os if rule == "any" else f"{rule}; npm os: {npm_os}"
                if not allowed:
                    job.status = "manual"
                    job.reason = f"package.json os restriction ({npm_os}); current host: {host}. " + job.reason
                    job.commands = []
            except (OSError, ValueError, TypeError):
                pass  # The manifest parser already reports invalid JSON.
        elif job.ecosystem == "python/uv":
            try:
                uv_os, allowed = uv_platform(path, host)
                if uv_os != "any":
                    job.platform = uv_os if rule == "any" else f"{rule}; uv: {uv_os}"
                if not allowed:
                    job.status = "manual"
                    job.reason = f"uv target environments ({uv_os}); current host: {host}. " + job.reason
                    job.commands = []
            except (OSError, ValueError, TypeError, AttributeError):
                pass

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
            job.reason += f"; {command[0]} exited {code}"
            return
    job.status = "completed"


def load_selection(root: Path, path: Path) -> set[str]:
    data = read_json(path)
    if data.get("schema_version") != 1 or not isinstance(data.get("root"), str) or Path(data["root"]).resolve() != root:
        raise ValueError("Selection belongs to a different project root or schema")
    ids = data.get("ids")
    if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or not re.fullmatch(r"[a-f0-9]{24}", x) for x in ids):
        raise ValueError("Selection must contain at least one valid job ID")
    return set(ids)


def failed_report_jobs(root: Path, path: Path) -> dict[str, dict]:
    """Support previous v1 reports; never trust or execute saved commands."""
    data = read_json(path)
    if (data.get("schema_version") not in (1, 2) or data.get("mode") != "apply"
            or not isinstance(data.get("root"), str) or Path(data["root"]).resolve() != root):
        raise ValueError("Retry requires an apply report for this same project root")
    rows = data.get("jobs")
    if not isinstance(rows, list):
        raise ValueError("Report has no jobs list")
    failed = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid report job")
        if row.get("status") != "failed":
            continue
        if not isinstance(row.get("path"), str) or not isinstance(row.get("ecosystem"), str):
            raise ValueError("Invalid failed report job")
        candidate = Path(row["path"]).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("Report references a path outside the selected root")
        identity = job_id(root, candidate, row["ecosystem"])
        failed[identity] = {"path": str(candidate), "ecosystem": row["ecosystem"]}
    return failed


def failed_ids(root: Path, path: Path) -> set[str]:
    return set(failed_report_jobs(root, path))


def choose_jobs(jobs: list[Job], ids: set[str] | None) -> tuple[list[Job], list[str]]:
    if ids is None:
        return jobs, []
    selected = [job for job in jobs if job.id in ids]
    return selected, sorted(ids - {job.id for job in selected})


def audit_job(job: Job) -> None:
    """Optional reporting only. Never runs audit fix; audit findings don't fail an install."""
    if job.status != "completed" or job.ecosystem not in ("javascript/npm", "javascript/pnpm"):
        return
    install = job.commands[0]
    prefix = install[:3] if install[0] == "npx" else install[:1]
    args = prefix + ["audit", "--json"]
    executable = shutil.which(args[0] + ".cmd") if os.name == "nt" else shutil.which(args[0])
    if not executable:
        job.audit = {"status": "unavailable", "reason": f"Missing {args[0]}"}
        return
    try:
        result = subprocess.run([executable, *args[1:]], cwd=job.path, check=False, timeout=180,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        data = json.loads(result.stdout)
        vulnerabilities = data.get("metadata", {}).get("vulnerabilities")
        if (not isinstance(vulnerabilities, dict) or not any(level in vulnerabilities for level in ("info", "low", "moderate", "high", "critical")) or data.get("error") or
                any(not isinstance(vulnerabilities.get(level, 0), int) or vulnerabilities.get(level, 0) < 0
                    for level in ("info", "low", "moderate", "high", "critical"))):
            raise ValueError("Registry did not return recognizable vulnerability counts")
        counts = {level: vulnerabilities.get(level, 0) for level in ("info", "low", "moderate", "high", "critical")}
        if result.returncode not in (0, 1) or (result.returncode != 0 and not sum(counts.values())):
            raise ValueError(f"Audit command failed (exit {result.returncode})")
        findings = []
        modern = data.get("vulnerabilities", {})
        legacy = data.get("advisories", {})
        if isinstance(modern, dict):
            for name, item in modern.items():
                if isinstance(item, dict):
                    findings.append({"package": str(name), "severity": item.get("severity"),
                                     "range": item.get("range"), "direct": item.get("isDirect"),
                                     "advisories": [{"title": v.get("title"), "url": v.get("url"), "severity": v.get("severity")}
                                                    for v in (item.get("via") or []) if isinstance(v, dict)]})
        if isinstance(legacy, dict):
            for item in legacy.values():
                if isinstance(item, dict):
                    findings.append({"package": item.get("module_name"), "severity": item.get("severity"),
                                     "range": item.get("vulnerable_versions"), "title": item.get("title"),
                                     "url": item.get("url")})
        job.audit = {"status": "findings" if sum(counts.values()) else "clear",
                     "counts": counts, "exit_code": result.returncode, "findings": findings}
        print(f"Audit {job.path}: {counts}", flush=True)
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, AttributeError) as exc:
        job.audit = {"status": "unavailable", "reason": str(exc)}
        print(f"Audit unavailable for {job.path}: {exc}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--apply", action="store_true", help="Execute ready jobs; default is plan only")
    parser.add_argument("--allow-unlocked", action="store_true", help="Permit resolution and lock creation")
    parser.add_argument("--allow-scripts", action="store_true", help="Allow JavaScript installation lifecycle scripts (trusted projects only)")
    parser.add_argument("--report", type=Path, help="Write a new JSON report; never overwrites")
    parser.add_argument("--include-references", action="store_true", help="Include nested references directories intentionally")
    filter_group = parser.add_mutually_exclusive_group()
    filter_group.add_argument("--selection", type=Path, help="Only job IDs selected from a reviewed scan")
    filter_group.add_argument("--retry-report", type=Path, help="Rescan and retry only failed jobs from an earlier apply report")
    parser.add_argument("--audit", action="store_true", help="Query configured npm/pnpm audit registries after successful installations; no fixes")
    ns = parser.parse_args(argv)
    root = ns.root.resolve()
    if not root.is_dir() or root == Path(root.anchor):
        parser.error("Choose an existing project/folder, not the filesystem root")
    if ns.report and ns.report.exists():
        parser.error("Report already exists; use a new filename")
    try:
        previous_failures = failed_report_jobs(root, ns.retry_report) if ns.retry_report else {}
        ids = load_selection(root, ns.selection) if ns.selection else set(previous_failures) if ns.retry_report else None
        jobs, missing = choose_jobs(discover(root, ns.allow_unlocked, ns.allow_scripts, ns.include_references), ids)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    unmatched_jobs = [{"id": identity, **previous_failures.get(identity, {})} for identity in missing]
    if missing:
        print(f"{len(missing)} selected/failed jobs no longer eligible or discoverable (excluded, changed or missing); no commands replayed.")
        for item in unmatched_jobs:
            print("  skipped:", item.get("path", item["id"]), item.get("ecosystem", ""))
    if ns.retry_report and not ids:
        print("Previous report has no failed jobs.")
    for job in jobs:
        print(f"{job.status:10} {job.ecosystem:20} {job.path} -- {job.reason}")
        for command in job.commands:
            print("  " + subprocess.list2cmdline(command))
    if ns.apply:
        for job in jobs:
            run_job(job)
            if ns.audit:
                audit_job(job)
    counts = {s: sum(j.status == s for j in jobs) for s in ("ready", "manual", "completed", "failed")}
    audit_summary = {status: sum(j.audit.get("status") == status for j in jobs)
                     for status in ("findings", "clear", "unavailable")}
    if ns.audit and ns.apply:
        print("Audit summary (project tasks, not unique vulnerabilities):", audit_summary)
    report = {"schema_version": 2, "root": str(root), "mode": "apply" if ns.apply else "plan",
              "allow_unlocked": ns.allow_unlocked, "allow_scripts": ns.allow_scripts,
              "host": HOST, "include_references": ns.include_references, "audit_requested": ns.audit,
              "unmatched_ids": missing, "unmatched_jobs": unmatched_jobs, "counts": counts, "audit_summary": audit_summary, "jobs": [asdict(j) for j in jobs]}
    print("\nSummary:", counts)
    if ns.report:
        ns.report.parent.mkdir(parents=True, exist_ok=True)
        with ns.report.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    if not ns.apply:
        return 0
    return 1 if counts["failed"] else 2 if counts["manual"] or missing or (not jobs and not ns.retry_report) else 0


if __name__ == "__main__":
    raise SystemExit(main())
