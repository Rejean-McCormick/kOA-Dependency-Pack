"""kOA Dependency Pack: Windows GUI (Python 3.12+, standard library only)."""
from __future__ import annotations

import os
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path
from datetime import datetime
from uuid import uuid4
try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    tk = filedialog = messagebox = ttk = None  # Headless command-builder tests remain usable.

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


class Launcher:
    def __init__(self, window: tk.Tk):
        self.window = window
        self.window.title(f"kOA Dependency Pack {VERSION}")
        self.window.geometry("1040x800")
        self.window.minsize(820, 700)
        self.window.configure(bg="#edf1f5")
        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.controls: list[ttk.Widget] = []
        self.profile = tk.StringVar(value="Full")
        self.folder = tk.StringVar()
        self.legacy = tk.BooleanVar(value=False)
        self.unlocked = tk.BooleanVar(value=False)
        self.scripts = tk.BooleanVar(value=False)
        self.docker = tk.BooleanVar(value=False)
        self.audit = tk.BooleanVar(value=False)
        self.references = tk.BooleanVar(value=False)
        self.selection = None
        self.selection_summary = tk.StringVar(value="No project tasks selected")
        for variable in (self.folder, self.unlocked, self.scripts, self.references):
            variable.trace_add("write", self.invalidate_selection)
        self.status = tk.StringVar(value="Ready")
        self.build()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.after(80, self.drain)

    def build(self):
        style = ttk.Style(self.window)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background="#edf1f5")
        style.configure("TLabel", background="#edf1f5", foreground="#22334a")
        style.configure("TCheckbutton", background="#edf1f5", foreground="#22334a")
        style.configure("TButton", padding=(12, 8))
        style.configure("Primary.TButton", background="#245caa", foreground="white",
                        font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton", background=[("disabled", "#a0aec0"), ("active", "#1b4687")])
        outer = ttk.Frame(self.window, padding=20)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="kOA Dependency Pack", font=("Segoe UI", 23, "bold")).pack(anchor="w")
        ttk.Label(outer, text=f"Workstation installer  /  v{VERSION}").pack(anchor="w", pady=(0, 16))
        config = ttk.Frame(outer)
        config.pack(fill="x")
        config.columnconfigure(1, weight=1)
        ttk.Label(config, text="Installation profile").grid(row=0, column=0, sticky="w", padx=(0, 12))
        chooser = ttk.Combobox(config, values=PROFILES, textvariable=self.profile, state="readonly", width=19)
        chooser.grid(row=0, column=1, sticky="w")
        self.controls.append(chooser)
        ttk.Label(config, text="Full includes GF/RGL, build, media and infrastructure tools.").grid(
            row=1, column=1, columnspan=2, sticky="w", pady=(3, 12))
        ttk.Label(config, text="Projects folder (optional)").grid(row=2, column=0, sticky="w", padx=(0, 12))
        entry = ttk.Entry(config, textvariable=self.folder)
        entry.grid(row=2, column=1, sticky="ew", padx=(0, 8))
        browse = ttk.Button(config, text="Browse…", command=self.browse)
        browse.grid(row=2, column=2, sticky="e")
        self.controls.extend([entry, browse])
        ttk.Label(config, text="Select trusted source repositories, scan, then choose the tasks to restore.").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(5, 7))
        options = ttk.Frame(outer)
        options.pack(fill="x")
        for i, (text, variable) in enumerate([
            ("Include legacy Python 3.10", self.legacy),
            ("Allow unlocked project dependencies", self.unlocked),
            ("Allow JavaScript lifecycle scripts", self.scripts),
            ("Check Docker engine (start Docker first)", self.docker),
            ("Audit npm/pnpm (query registry; no fixes)", self.audit),
            ("Include reference folders (advanced)", self.references),
        ]):
            cb = ttk.Checkbutton(options, text=text, variable=variable)
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 18), pady=3)
            self.controls.append(cb)

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(15, 11))
        for label, action, style_name in [
            ("Install everything", "install", "Primary.TButton"),
            ("Preview", "plan", "TButton"),
            ("Verify", "verify", "TButton"),
        ]:
            button = ttk.Button(actions, text=label, style=style_name, command=lambda a=action: self.start(a))
            button.pack(side="left", padx=(0, 9))
            self.controls.append(button)
        ttk.Button(actions, text="Open logs", command=self.open_logs).pack(side="right")
        project_actions = ttk.Frame(outer)
        project_actions.pack(fill="x", pady=(0, 9))
        for label, callback in [
            ("Scan & select projects", self.scan_projects),
            ("Restore selected", lambda: self.start("projects")),
            ("Retry failed…", self.retry_failed),
        ]:
            button = ttk.Button(project_actions, text=label, command=callback)
            button.pack(side="left", padx=(0, 9))
            self.controls.append(button)
        ttk.Label(outer, textvariable=self.selection_summary).pack(anchor="w", pady=(0, 5))
        bar = ttk.Frame(outer)
        bar.pack(fill="x", pady=(0, 7))
        ttk.Label(bar, textvariable=self.status, font=("Segoe UI", 10, "bold")).pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=160)
        self.progress.pack(side="right")

        console = ttk.Frame(outer)
        console.pack(fill="both", expand=True)
        self.log = tk.Text(console, wrap="word", relief="flat", bg="#172435", fg="#e4edf6",
                           insertbackground="white", font=("Consolas", 10), padx=12, pady=10, state="disabled")
        scroll = ttk.Scrollbar(console, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.append("Ready. Preview the plan, or install after reviewing the package list and license terms.\n"
                    "Internet access is required. Windows may show elevation prompts or request a restart.\n")

    def browse(self):
        selected = filedialog.askdirectory(title="Choose trusted source repositories")
        if selected:
            self.folder.set(selected)

    def append(self, text: str):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def open_logs(self):
        try:
            path = ROOT / "logs"
            path.mkdir(exist_ok=True)
            os.startfile(str(path))
        except OSError as exc:
            messagebox.showerror("Logs", str(exc), parent=self.window)

    def invalidate_selection(self, *_):
        self.selection = None
        self.selection_summary.set("No project tasks selected — scan after changing the folder or restore settings")

    def project_settings(self):
        raw = self.folder.get().strip()
        if not raw:
            raise ValueError("Choose a folder of trusted projects first.")
        root = Path(raw).resolve()
        if not root.is_dir() or root == Path(root.anchor):
            raise ValueError("Choose an existing folder, not a drive root.")
        return (str(root), self.unlocked.get(), self.scripts.get(), self.references.get())

    def set_busy(self, busy, text):
        self.busy = busy
        for ctrl in self.controls:
            ctrl.state(["disabled"] if busy else ["!disabled"])
        self.status.set(text)
        if busy:
            self.progress.start(12)
        else:
            self.progress.stop()

    def scan_projects(self):
        if self.busy:
            return
        try:
            settings = self.project_settings()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Project scan", str(exc), parent=self.window)
            return
        self.set_busy(True, "Scanning trusted manifests…")
        def scan():
            try:
                from tools import koa_projects
                root, unlocked, scripts, references = settings
                jobs = koa_projects.discover(Path(root), unlocked, scripts, references)
                self.events.put(("scan", (settings, jobs, None)))
            except Exception as exc:
                self.events.put(("scan", (settings, [], str(exc))))
        threading.Thread(target=scan, daemon=True).start()

    def show_selection(self, settings, jobs):
        dialog = tk.Toplevel(self.window)
        dialog.title("Select project dependency tasks")
        dialog.geometry("1040x580")
        dialog.minsize(800, 430)
        dialog.transient(self.window)
        dialog.grab_set()
        panel = ttk.Frame(dialog, padding=15)
        panel.pack(fill="both", expand=True)
        ready = {j.id for j in jobs if j.status == "ready"}
        selected = set(self.selection[1]) & ready if self.selection and self.selection[0] == settings else set()
        ttk.Label(panel, text=f"{len(jobs)} tasks found • {len(ready)} ready • {len(jobs)-len(ready)} manual",
                  font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(panel, text="Only ready tasks can be restored. Reference folders and backups are excluded by default.").pack(anchor="w", pady=(3, 9))
        search = tk.StringVar()
        searchrow = ttk.Frame(panel)
        searchrow.pack(fill="x", pady=(0, 7))
        ttk.Label(searchrow, text="Filter").pack(side="left", padx=(0, 8))
        ttk.Entry(searchrow, textvariable=search).pack(side="left", fill="x", expand=True)
        view = ttk.Frame(panel)
        view.pack(fill="both", expand=True)
        tree = ttk.Treeview(view, columns=("status", "system", "project", "reason"), show="headings", selectmode="extended")
        for col, title, width in [("status","Status",85),("system","Manager / platform",155),("project","Project",315),("reason","Reason",430)]:
            tree.heading(col, text=title)
            tree.column(col, width=width, minwidth=60, stretch=(col in ("project","reason")))
        scroll = ttk.Scrollbar(view, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(view, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        view.rowconfigure(0, weight=1)
        view.columnconfigure(0, weight=1)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        tree.tag_configure("manual", foreground="#657488")
        visible = set()
        counter = tk.StringVar()
        def remember():
            selected.difference_update(visible)
            selected.update(set(tree.selection()) & ready)
        def refresh(*_, preserve=True):
            if preserve:
                remember()
            children = tree.get_children()
            if children:
                tree.delete(*children)
            visible.clear()
            query = search.get().casefold().strip()
            for job in sorted(jobs, key=lambda j: (j.status != "ready", j.path.casefold(), j.ecosystem)):
                relative = str(Path(job.path).relative_to(Path(settings[0])))
                values = (job.status, f"{job.ecosystem} / {job.platform}", relative, job.reason)
                if query and query not in " ".join(values).casefold():
                    continue
                tree.insert("", "end", iid=job.id, values=values, tags=("manual",) if job.id not in ready else ())
                visible.add(job.id)
            tree.selection_set(tuple(visible & selected))
            counter.set(f"{len(selected)} selected")
        def select_all():
            selected.update(ready)
            refresh(preserve=False)
        def clear():
            selected.clear()
            refresh(preserve=False)
        def chosen(_event=None):
            remember()
            counter.set(f"{len(selected)} selected")
        def use():
            remember()
            self.selection = (settings, frozenset(selected))
            self.selection_summary.set(f"{len(selected)} ready project tasks selected")
            dialog.destroy()
        search.trace_add("write", refresh)
        tree.bind("<<TreeviewSelect>>", chosen)
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Select all ready", command=select_all).pack(side="left")
        ttk.Button(buttons, text="Clear", command=clear).pack(side="left", padx=8)
        ttk.Label(buttons, textvariable=counter).pack(side="left", padx=8)
        ttk.Button(buttons, text="Use selection", style="Primary.TButton", command=use).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right", padx=8)
        refresh(preserve=False)

    def save_selection(self):
        settings = self.project_settings()
        if not self.selection or self.selection[0] != settings or not self.selection[1]:
            raise ValueError("Scan & select at least one ready project task before restoring projects.")
        logs = ROOT / "logs"
        logs.mkdir(exist_ok=True)
        path = logs / f"selection-{uuid4().hex}.json"
        with path.open("x", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "root": settings[0], "ids": sorted(self.selection[1])}, f, indent=2)
        return str(path)

    def retry_failed(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(title="Choose an earlier project apply report",
                initialdir=str(ROOT / "logs"), filetypes=[("JSON project report","*.json")])
        if not path:
            return
        try:
            from tools import koa_projects
            data = koa_projects.read_json(Path(path))
            root = Path(data["root"]).resolve()
            if not root.is_dir() or root == Path(root.anchor):
                raise ValueError("Report root is not an available project directory.")
            ids = koa_projects.failed_ids(root, Path(path))
            if not ids:
                messagebox.showinfo("Retry", "No failed tasks in the selected report.", parent=self.window)
                return
            self.folder.set(str(root))
            if not messagebox.askyesno("Retry failed tasks",
                    f"Retry {len(ids)} failed tasks from this report?\n\n{root}\n\n"
                    "Current manifests will be rescanned. Excluded, unsupported, or changed tasks will not be forced. "
                    "Only continue if these source repositories are trusted.", parent=self.window):
                return
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Retry report", str(exc), parent=self.window)
            return
        self.start("projects", retry_report=path)

    def start(self, action, retry_report=""):
        if self.busy:
            return
        try:
            project_root = self.folder.get().strip() if action != "verify" else ""
            selection_file = ""
            if action == "projects" and not project_root:
                raise ValueError("Choose a folder and scan & select projects first.")
            if action in ("install", "projects") and project_root and not retry_report:
                selection_file = self.save_selection()
            commands = build_commands(action, self.profile.get(), project_root,
                                      self.legacy.get(), self.unlocked.get(), self.scripts.get(), self.docker.get(),
                                      selection_file, retry_report, self.audit.get(), self.references.get())
        except (OSError, ValueError) as exc:
            messagebox.showerror("Cannot start", str(exc), parent=self.window)
            return
        if action in ("install", "projects"):
            warning = (f"Install the {self.profile.get()} profile and verify it afterwards?\n\n"
                       "This downloads software from official package sources, accepts package license agreements "
                       "and may require administrator prompts or a restart. Review Docker licensing if selected. "
                       "No machine-wide execution policy is changed.")
            if action == "projects":
                warning = "Restore selected or previously failed project dependencies only? No system packages will be installed."
            if project_root:
                warning += "\n\nProject restoration may replace .venv/node_modules and run trusted build backends."
                if self.unlocked.get():
                    warning += " Unlocked resolution may create or modify lockfiles."
                if self.scripts.get():
                    warning += " JavaScript lifecycle scripts can execute code."
                if self.audit.get():
                    warning += " Audit queries configured package registries with dependency metadata; no fixes are applied."
            if not messagebox.askyesno("Confirm installation", warning, parent=self.window):
                return
        def confirm_unblock(files):
            names = "\n".join("  - " + name for name in files)
            return messagebox.askyesno(
                "Downloaded scripts",
                "Windows marked these pack scripts as downloaded from the Internet:\n\n"
                + names
                + "\n\nOnly continue if you have reviewed and trust this repository. "
                "Remove the Internet marker from these pack files only? "
                "No permanent PowerShell execution-policy change will be made.",
                parent=self.window,
            )

        self.status.set("Checking PowerShell policy…")
        self.window.update_idletasks()
        try:
            ready, preflight = prepare_pack_scripts(confirm_unblock)
        except (OSError, RuntimeError) as exc:
            self.status.set("PowerShell preflight failed")
            self.append(f"\nPowerShell preflight failed: {exc}\n")
            messagebox.showerror("PowerShell preflight", str(exc), parent=self.window)
            return
        if not ready:
            self.status.set("Cancelled")
            self.append(preflight + "\n")
            return

        self.busy = True
        for ctrl in self.controls:
            ctrl.state(["disabled"])
        self.status.set("Running — keep this window open")
        self.progress.start(12)
        self.append("\n" + "=" * 56 + "\n")
        threading.Thread(target=self.worker, args=(commands, preflight), daemon=True).start()

    def worker(self, commands, preflight):
        codes = []
        result = "Could not complete"
        receipt = None
        def emit(text):
            self.events.put(("line", text))
            if receipt is not None:
                receipt.write(text)
                receipt.flush()
        try:
            logdir = ROOT / "logs"
            logdir.mkdir(exist_ok=True)
            logfile = logdir / f"launcher-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.log"
            receipt = logfile.open("x", encoding="utf-8")
            emit(f"Launcher log: {logfile}\n")
            emit(preflight + "\n")
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["PYTHONUNBUFFERED"] = "1"
            for label, command in commands:
                emit(f"\n--- {label} ---\n")
                # No cmd.exe interpolation: paths with spaces and user input stay arguments.
                with subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      bufsize=-1,
                                      creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                    assert proc.stdout is not None
                    for raw_line in proc.stdout:
                        emit(decode_output(raw_line))
                    code = proc.wait()
                codes.append(code)
                emit(f"Exit code: {code}\n")
            result = "Completed" if all(c == 0 for c in codes) else (
                "Completed with pending steps" if all(c in (0, 2) for c in codes) else
                "One or more steps failed")
        except Exception as exc:
            self.events.put(("line", f"Could not launch operation: {exc}\n"))
            result = "Could not launch"
        finally:
            if receipt is not None:
                receipt.close()
            self.events.put(("done", result))

    def drain(self):
        # Limit work per tick so a verbose installer cannot freeze the UI.
        for _ in range(200):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                self.append(value)
            elif kind == "scan":
                settings, jobs, error = value
                self.set_busy(False, "Scan failed" if error else "Scan complete")
                if error:
                    messagebox.showerror("Project scan", error, parent=self.window)
                else:
                    self.append(f"\nScan complete: {len(jobs)} project dependency tasks.\n")
                    self.show_selection(settings, jobs)
            else:
                self.set_busy(False, value)
                self.append(f"\n{value}. Review the output and logs.\n")
        self.window.after(80, self.drain)

    def close(self):
        if self.busy:
            messagebox.showinfo("Installation running", "Wait for the current installer to finish before closing.",
                                parent=self.window)
        else:
            self.window.destroy()


def main():
    if os.name != "nt":
        raise SystemExit("Use tools/install-linux-baseline.sh on Linux/WSL.")
    if tk is None:
        raise SystemExit("Tkinter is missing. Use START.cmd to repair the launcher prerequisite.")
    if sys.version_info < (3, 12):
        tk.Tk().withdraw()
        messagebox.showerror("Python version", "Run START.cmd to open with Python 3.12 or newer.")
        return
    root = tk.Tk()
    Launcher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
