"""kOA Dependency Pack: Windows GUI (Python 3.12+, standard library only)."""
from __future__ import annotations

import os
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


def build_commands(action: str, profile: str, project_root: str = "",
                   legacy_python: bool = False, allow_unlocked: bool = False,
                   allow_scripts: bool = False, docker_engine: bool = False) -> list[tuple[str, list[str]]]:
    if profile not in PROFILES:
        raise ValueError("Unknown profile.")
    if project_root:
        path = Path(project_root).resolve()
        if not path.is_dir() or path == Path(path.anchor):
            raise ValueError("Choose an existing project directory, not a drive root.")
        project_root = str(path)

    install = ["-Profile", profile]
    verify = ["-Profile", profile]
    if profile == "Full":
        install.append("-InstallGF")
        verify.append("-IncludeGF")
    if legacy_python:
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
    if action == "plan":
        jobs = [("Installation plan", ps_command("Install.ps1", *install, "-Plan"))]
        if project_root:
            python = Path(sys.executable).with_name("python.exe")
            scan = [str(python), "-u", str(ROOT / "tools" / "koa_projects.py"), project_root]
            if allow_unlocked:
                scan.append("--allow-unlocked")
            if allow_scripts:
                scan.append("--allow-scripts")
            jobs.append(("Project dependency plan", scan))
        return jobs
    if action == "install":
        return [("Install and restore", ps_command("Install.ps1", *install, "-Yes")),
                ("Verify workstation", ps_command("Verify.ps1", *verify))]
    if action == "verify":
        return [("Verify workstation", ps_command("Verify.ps1", *verify))]
    raise ValueError("Unknown action.")


class Launcher:
    def __init__(self, window: tk.Tk):
        self.window = window
        self.window.title(f"kOA Dependency Pack {VERSION}")
        self.window.geometry("960x720")
        self.window.minsize(720, 620)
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
        ttk.Label(config, text="Leave blank to install only workstation tools. Select trusted source repositories only.").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(5, 7))
        options = ttk.Frame(outer)
        options.pack(fill="x")
        for i, (text, variable) in enumerate([
            ("Include legacy Python 3.10", self.legacy),
            ("Allow unlocked project dependencies", self.unlocked),
            ("Allow JavaScript lifecycle scripts", self.scripts),
            ("Check Docker engine (start Docker first)", self.docker),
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

    def start(self, action):
        if self.busy:
            return
        try:
            commands = build_commands(action, self.profile.get(), self.folder.get().strip() if action != "verify" else "",
                                      self.legacy.get(), self.unlocked.get(), self.scripts.get(), self.docker.get())
        except (OSError, ValueError) as exc:
            messagebox.showerror("Cannot start", str(exc), parent=self.window)
            return
        if action == "install":
            warning = (f"Install the {self.profile.get()} profile and verify it afterwards?\n\n"
                       "This downloads software from official package sources, accepts package license agreements "
                       "and may require administrator prompts or a restart. Review Docker licensing if selected. "
                       "No machine-wide execution policy is changed.")
            if self.folder.get().strip():
                warning += "\n\nProject restoration may replace .venv/node_modules and run trusted build backends."
                if self.unlocked.get():
                    warning += " Unlocked resolution may create or modify lockfiles."
                if self.scripts.get():
                    warning += " JavaScript lifecycle scripts can execute code."
            if not messagebox.askyesno("Confirm installation", warning, parent=self.window):
                return
        self.busy = True
        for ctrl in self.controls:
            ctrl.state(["disabled"])
        self.status.set("Running — keep this window open")
        self.progress.start(12)
        self.append("\n" + "=" * 56 + "\n")
        threading.Thread(target=self.worker, args=(commands,), daemon=True).start()

    def worker(self, commands):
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
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["PYTHONUNBUFFERED"] = "1"
            for label, command in commands:
                emit(f"\n--- {label} ---\n")
                # No cmd.exe interpolation: paths with spaces and user input stay arguments.
                with subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding="utf-8", errors="replace", bufsize=1,
                                      creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        emit(line)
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
            else:
                self.busy = False
                self.progress.stop()
                self.status.set(value)
                for ctrl in self.controls:
                    ctrl.state(["!disabled"])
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
