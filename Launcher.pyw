"""kOA Dependency Pack: Windows GUI (Python 3.12+, standard library only)."""
from __future__ import annotations

import os
import json
import subprocess
import sys
from pathlib import Path
try:
    import tkinter as tk
    from tkinter import messagebox
except ImportError:
    tk = messagebox = None  # Headless command-builder tests remain usable.

ROOT = Path(__file__).resolve().parent
PROFILES = ("Full", "Core", "Build", "Infrastructure", "Media")
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
    r"System32\WindowsPowerShell\v1.0\powershell.exe"
)


def ps_command(script: str, *args: str) -> list[str]:
    """Use process-only RemoteSigned; do not change machine policy."""
    return [str(POWERSHELL), "-NoLogo", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "RemoteSigned", "-File", str(ROOT / script), *args]



# The only pack files eligible for removing an Internet zone marker.
PACK_SCRIPTS = (
    "Install.ps1", "Verify.ps1", "tools/Common.psm1",
    "tools/Install-GF.ps1", "tools/Start-Launcher.ps1",
)


def policy_command(unblock: bool = False) -> list[str]:
    """Inspect/optionally unblock reviewed pack scripts; never set machine policy."""
    names = ",".join("'" + name + "'" for name in PACK_SCRIPTS)
    source = (
        "$ErrorActionPreference = 'Stop'; "
        "try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch { }; "
        f"$files = @({names}); "
        "$policy = [string](Get-ExecutionPolicy); "
        "$findBlocked = { @($files | Where-Object { "
        "(Test-Path -LiteralPath $_ -PathType Leaf) -and "
        "(Get-Item -LiteralPath $_ -Stream Zone.Identifier -ErrorAction SilentlyContinue) "
        "}) }; "
        "$blocked = @(& $findBlocked); "
    )
    if unblock:
        # Execute only after explicit user confirmation. Refuse an enforced signed-only policy.
        source += (
            "if ($policy -in @('RemoteSigned','Unrestricted','Bypass')) { "
            "$blocked | ForEach-Object { Unblock-File -LiteralPath $_ -ErrorAction Stop }; "
            "$blocked = @(& $findBlocked) }; "
        )
    source += ("$json = [pscustomobject]@{ policy = $policy; blocked = @($blocked) } | ConvertTo-Json -Compress; "
               "Write-Output ('KOA_POLICY_JSON:' + $json)")
    return [str(POWERSHELL), "-NoLogo", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "RemoteSigned", "-Command", source]


def inspect_policy(unblock: bool = False) -> dict:
    """Use a fixed local PowerShell command, not a downloaded or generated script."""
    for file in PACK_SCRIPTS:
        path = ROOT / file
        if not path.is_file() or not path.resolve().is_relative_to(ROOT):
            raise RuntimeError(f"Missing or external pack script: {file}. Re-extract the trusted repository.")
    try:
        result = subprocess.run(
            policy_command(unblock), cwd=ROOT, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
            encoding="utf-8-sig", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("PowerShell policy check timed out. Try again.") from exc
    if result.returncode != 0:
        raise RuntimeError(f"PowerShell policy check failed (exit {result.returncode}):\n{result.stdout.strip()}")
    try:
        payloads = [line.removeprefix("KOA_POLICY_JSON:") for line in result.stdout.splitlines()
                    if line.startswith("KOA_POLICY_JSON:")]
        if len(payloads) != 1:
            raise ValueError("Missing or ambiguous policy response.")
        data = json.loads(payloads[0])
        if not isinstance(data, dict) or not isinstance(data.get("policy"), str):
            raise ValueError("Missing effective policy.")
        blocked = data.get("blocked")
        if not isinstance(blocked, list) or any(name not in PACK_SCRIPTS for name in blocked):
            raise ValueError("Unexpected script list.")
    except (ValueError, TypeError) as exc:
        raise RuntimeError("Could not interpret the PowerShell policy check.") from exc
    return data


def prepare_pack_scripts(confirm) -> tuple[bool, str]:
    """No modification without explicit consent; honor enforced policy."""
    data = inspect_policy()
    if data["policy"] not in ("RemoteSigned", "Unrestricted", "Bypass"):
        raise RuntimeError(
            f"Effective PowerShell policy: {data['policy']}. "
            "A signed-only or restricted organizational policy may override the launcher. "
            "Contact your administrator; no execution policy has been changed."
        )
    blocked = data["blocked"]
    if not blocked:
        return True, "PowerShell preflight: no Internet-marked pack scripts; policy " + data["policy"] + "."
    if not confirm(blocked):
        return False, "Cancelled: downloaded scripts were not unblocked."
    after = inspect_policy(unblock=True)
    if after["policy"] not in ("RemoteSigned", "Unrestricted", "Bypass") or after["blocked"]:
        raise RuntimeError("Some scripts remain blocked, or policy changed. Check PowerShell policy and file permissions.")
    return True, "PowerShell preflight: reviewed pack scripts unblocked; no execution policy changed."


def decode_output(raw: bytes) -> str:
    """Prefer UTF-8, fall back to the Windows console code page for early errors."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return raw.decode("oem", errors="replace")
        except LookupError:
            return raw.decode("cp1252", errors="replace")


def build_commands(action: str, profile: str, project_root: str = "",
                   legacy_python: bool = False, allow_unlocked: bool = False,
                   allow_scripts: bool = False, docker_engine: bool = False,
                   selection_file: str = "", retry_report: str = "", audit_projects: bool = False,
                   include_references: bool = False) -> list[tuple[str, list[str]]]:
    if profile not in PROFILES:
        raise ValueError("Unknown profile.")
    if project_root:
        path = Path(project_root).resolve()
        if not path.is_dir() or path == Path(path.anchor):
            raise ValueError("Choose an existing project directory, not a drive root.")
        project_root = str(path)

    if selection_file and retry_report:
        raise ValueError("Choose a selection or a retry report, not both.")
    if (selection_file or retry_report or action == "projects") and not project_root:
        raise ValueError("Choose a project root.")
    install = ["-Profile", profile]
    verify = ["-Profile", profile]
    if profile == "Full" and action != "projects":
        install.append("-InstallGF")
        verify.append("-IncludeGF")
    if legacy_python and action != "projects":
        install.append("-LegacyPython")
        verify.append("-LegacyPython")
    if docker_engine:
        verify.append("-CheckDockerEngine")
    if project_root:
        install.extend(["-ProjectRoot", project_root])
        if allow_unlocked:
            install.append("-AllowUnlocked")
        if allow_scripts:
            install.append("-AllowProjectScripts")
        if selection_file:
            install.extend(["-SelectionFile", selection_file])
        if retry_report:
            install.extend(["-RetryReport", retry_report])
        if audit_projects:
            install.append("-AuditProjects")
        if include_references:
            install.append("-IncludeReferences")
    if action == "plan":
        jobs = [("Installation plan", ps_command("Install.ps1", *install, "-Plan"))]
        if project_root:
            python = Path(sys.executable).with_name("python.exe")
            scan = [str(python), "-u", str(ROOT / "tools" / "koa_projects.py"), project_root]
            if allow_unlocked:
                scan.append("--allow-unlocked")
            if allow_scripts:
                scan.append("--allow-scripts")
            if include_references:
                scan.append("--include-references")
            if selection_file:
                scan.extend(["--selection", selection_file])
            jobs.append(("Project dependency plan", scan))
        return jobs
    if action == "install":
        return [("Install and restore", ps_command("Install.ps1", *install, "-Yes")),
                ("Verify workstation", ps_command("Verify.ps1", *verify))]
    if action == "projects":
        return [("Restore projects only", ps_command("Install.ps1", *install, "-ProjectOnly", "-Yes"))]
    if action == "verify":
        return [("Verify workstation", ps_command("Verify.ps1", *verify))]
    raise ValueError("Unknown action.")


def main():
    if os.name != "nt":
        raise SystemExit("Use tools/install-linux-baseline.sh on Linux/WSL.")
    if tk is None:
        raise SystemExit("Tkinter is missing. Use START.cmd to repair the launcher prerequisite.")
    if sys.version_info < (3, 12):
        tk.Tk().withdraw()
        messagebox.showerror("Python version", "Run START.cmd to open with Python 3.12 or newer.")
        return
    from tools.launcher_ui import Launcher
    root = tk.Tk()
    Launcher(root, ROOT, VERSION, build_commands, prepare_pack_scripts, decode_output)
    root.mainloop()


if __name__ == "__main__":
    main()
