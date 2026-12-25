"""Native Facet launcher: one workspace, explicit consent, asynchronous work."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

from tools import koa_projects
from tools.facet_ui import apply_styles, colors
from tools.launcher_model import (Selection, operation_status, phase_status,
                                  project_snapshot, verify_snapshot,
                                  read_preferences, write_preferences)


OPTIONS = (
    ("legacy", "Include Python 3.10", "Optional legacy runtime for older projects."),
    ("unlocked", "Allow unlocked dependencies", "May create or modify lockfiles. Locked restores are preferred."),
    ("scripts", "Allow JavaScript lifecycle scripts", "Can execute code from dependencies. Enable only for trusted sources."),
    ("docker", "Check Docker engine", "Verifies the engine if running; does not start Docker."),
    ("audit", "Audit npm / pnpm", "Sends dependency metadata to configured registries; never applies fixes."),
    ("references", "Include reference folders", "Backups and archives remain excluded."),
)


class Launcher:
    def __init__(self, window, root, version, build_commands, prepare_scripts, decode_output):
        self.window, self.root, self.version = window, Path(root), version
        self.build_commands, self.prepare_scripts, self.decode_output = build_commands, prepare_scripts, decode_output
        self.logs = self.root / "logs"
        self.prefs = self.logs / "launcher.local.json"
        saved = read_preferences(self.prefs)
        self.theme = saved["theme"]
        self.folder = tk.StringVar(value=saved["folder"])
        self.profile = tk.StringVar(value="Full")
        self.query = tk.StringVar()
        self.scope = tk.StringVar(value="All tasks")
        self.flags = {key: tk.BooleanVar(value=False) for key, _, _ in OPTIONS}
        self.state = Selection()
        self.job_index = {}
        self.scan_settings = None
        self.events = queue.Queue(maxsize=3000)
        self.busy = False
        self.controls = []
        self.phase_rows = []
        self.filter_timer = None
        self.history_timer = None
        self.log_visible = False
        self.last_status_role = "muted"
        self.manifest = json.loads((self.root / "manifests/workstation.windows.json").read_text(encoding="utf-8"))
        self.c = apply_styles(window, self.root, self.theme)
        self.build()
        self.folder.trace_add("write", self.invalidate)
        for key in ("unlocked", "scripts", "references"):
            self.flags[key].trace_add("write", self.invalidate)
        self.flags["legacy"].trace_add("write", self.profile_summary)
        self.profile.trace_add("write", self.profile_summary)
        self.query.trace_add("write", self.schedule_filter)
        self.scope.trace_add("write", self.schedule_filter)
        self.refresh()
        self.profile_summary()
        self.refresh_history()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.after(80, self.drain)

    def button(self, parent, label, command, *, primary=False, lock=True, **kw):
        b = ttk.Button(parent, text=label, command=command, style="Primary.TButton" if primary else "TButton", **kw)
        if lock:
            self.controls.append(b)
        return b

    def build(self):
        w = self.window
        w.title("kOA Dependency Pack")
        w.minsize(850, 620)
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        w.geometry(f"{min(1220, max(850, sw - 80))}x{min(840, max(620, sh - 100))}")
        shell = ttk.Frame(w, padding=(24, 17, 24, 18))
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(1, weight=1)
        header = ttk.Frame(shell)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.columnconfigure(1, weight=1)
        try:
            self.logo = tk.PhotoImage(file=str(self.root / "assets/logo_k.png")).subsample(2, 2)
            logo_panel = ttk.Frame(header, padding=7, style="Brand.TFrame")
            logo_panel.grid(row=0, column=0, rowspan=2, padx=(0, 15), sticky="ns")
            self.logo_label = tk.Label(logo_panel, image=self.logo, bd=0, background=colors(self.root, "light")["surface"])
            self.logo_label.pack(expand=True)
            w.iconphoto(True, self.logo)
        except tk.TclError:
            ttk.Label(header, text="kOA", style="Header.TLabel").grid(row=0, column=0, padx=(0, 12))
        ttk.Label(header, text="kOA Dependency Pack", style="Title.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Label(header, text=f"Windows workstation setup  ·  v{self.version}", style="Meta.TLabel").grid(row=1, column=1, sticky="w")
        self.theme_btn = self.button(header, "Dark mode" if self.theme == "light" else "Light mode", self.toggle_theme, lock=False)
        self.theme_btn.grid(row=0, column=2, rowspan=2, padx=(12, 7))
        self.advanced_btn = self.button(header, "Settings", self.advanced)
        self.advanced_btn.grid(row=0, column=3, rowspan=2)

        body = ttk.Frame(shell)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=0, minsize=272)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left = ttk.Frame(body, padding=17, style="Panel.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(5, weight=1)
        ttk.Label(left, text="Workstation", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(left, text="Installation profile", style="SurfaceMeta.TLabel").grid(row=1, column=0, sticky="w", pady=(15, 5))
        self.profile_box = ttk.Combobox(left, values=tuple(self.manifest["profiles"]), textvariable=self.profile, state="readonly", width=24)
        self.profile_box.grid(row=2, column=0, sticky="ew")
        self.controls.append(self.profile_box)
        self.package_text = ttk.Label(left, style="Surface.TLabel", wraplength=246, justify="left")
        self.package_text.grid(row=3, column=0, sticky="nw", pady=(14, 7))
        self.runtime_text = ttk.Label(left, style="SurfaceMeta.TLabel", wraplength=246, justify="left")
        self.runtime_text.grid(row=4, column=0, sticky="nw")
        ttk.Frame(left, style="Surface.TFrame").grid(row=5, column=0, sticky="nsew")
        self.preview_btn = self.button(left, "Preview plan", lambda: self.start("plan"))
        self.preview_btn.grid(row=6, column=0, sticky="ew", pady=(8, 7))
        self.verify_btn = self.button(left, "Verify workstation", lambda: self.start("verify"))
        self.verify_btn.grid(row=7, column=0, sticky="ew", pady=(0, 7))
        self.install_btn = self.button(left, "Install & verify", lambda: self.start("install"), primary=True)
        self.install_btn.grid(row=8, column=0, sticky="ew", pady=(0, 12))
        ttk.Separator(left).grid(row=9, column=0, sticky="ew", pady=(0, 10))
        self.verification = ttk.Label(left, text="", style="muted.SurfaceStatus.TLabel", wraplength=246, justify="left")
        self.verification.grid(row=10, column=0, sticky="w")

        right = ttk.Frame(body, padding=17, style="Panel.TFrame")
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(5, weight=1)
        ttk.Label(right, text="Project dependencies", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        source = ttk.Frame(right, style="Surface.TFrame")
        source.grid(row=1, column=0, sticky="ew", pady=(12, 9))
        source.columnconfigure(0, weight=1)
        self.folder_entry = ttk.Entry(source, textvariable=self.folder)
        self.folder_entry.grid(row=0, column=0, sticky="ew")
        self.controls.append(self.folder_entry)
        self.button(source, "Browse…", self.browse).grid(row=0, column=1, padx=(7, 0))
        self.button(source, "Scan", self.scan).grid(row=0, column=2, padx=(7, 0))
        self.summary = ttk.Label(right, style="Surface.TLabel", text="Choose a trusted source folder.")
        self.summary.grid(row=2, column=0, sticky="w", pady=(0, 9))
        filterbar = ttk.Frame(right, style="Surface.TFrame")
        filterbar.grid(row=3, column=0, sticky="ew", pady=(0, 7))
        filterbar.columnconfigure(1, weight=1)
        ttk.Label(filterbar, text="Filter", style="SurfaceMeta.TLabel").grid(row=0, column=0, padx=(0, 8))
        self.search_entry = ttk.Entry(filterbar, textvariable=self.query)
        self.search_entry.grid(row=0, column=1, sticky="ew")
        self.scope_box = ttk.Combobox(filterbar, textvariable=self.scope, state="readonly", width=12,
                                     values=("All tasks", "Ready", "Manual", "Selected"))
        self.scope_box.grid(row=0, column=2, padx=(7, 0))
        selectionbar = ttk.Frame(right, style="Surface.TFrame")
        selectionbar.grid(row=4, column=0, sticky="ew", pady=(0, 7))
        self.all_btn = self.button(selectionbar, "Select all ready", self.select_all)
        self.all_btn.pack(side="left")
        self.clear_btn = self.button(selectionbar, "Clear selection", self.clear_selection)
        self.clear_btn.pack(side="left", padx=(7, 0))
        self.visible_count = ttk.Label(selectionbar, style="SurfaceMeta.TLabel")
        self.visible_count.pack(side="right", padx=(6, 0))
        table = ttk.Frame(right, style="Surface.TFrame")
        table.grid(row=5, column=0, sticky="nsew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=("pick", "project", "manager", "status"),
                                 show="headings", selectmode="browse", height=5)
        for col, title, width, minwidth, stretch in (
            ("pick", "Use", 48, 48, False), ("project", "Project", 280, 120, True),
            ("manager", "Manager", 125, 90, True), ("status", "State", 82, 68, False)):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=minwidth, stretch=stretch, anchor="center" if col == "pick" else "w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        sc = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        sc.grid(row=0, column=1, sticky="ns")
        sx = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        sx.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=sc.set, xscrollcommand=sx.set)
        self.tree.bind("<ButtonRelease-1>", self.click_row)
        self.tree.bind("<space>", self.key_toggle)
        self.tree.bind("<<TreeviewSelect>>", self.row_detail)
        self.tree.bind("<Double-1>", self.double_click)
        detailbar = ttk.Frame(right, style="Surface.TFrame")
        detailbar.grid(row=6, column=0, sticky="ew", pady=(9, 8))
        detailbar.columnconfigure(0, weight=1)
        self.detail = ttk.Label(detailbar, text="Scan examines local manifests without installing anything.",
                                style="SurfaceMeta.TLabel", wraplength=430, justify="left")
        self.detail.grid(row=0, column=0, sticky="w")
        self.details_btn = self.button(detailbar, "Task details…", self.task_details, lock=False)
        self.details_btn.grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.details_btn.state(["disabled"])
        detailbar.bind("<Configure>", lambda e: self.detail.configure(wraplength=max(160, e.width - 126)))
        actions = ttk.Frame(right, style="Surface.TFrame")
        actions.grid(row=7, column=0, sticky="ew")
        self.restore_btn = self.button(actions, "Restore selected", lambda: self.start("projects"), primary=True)
        self.restore_btn.pack(side="left")
        self.retry_btn = self.button(actions, "Retry failed…", self.retry)
        self.retry_btn.pack(side="left", padx=(8, 0))
        ttk.Separator(right).grid(row=8, column=0, sticky="ew", pady=(12, 8))
        self.project_history = ttk.Label(right, style="SurfaceMeta.TLabel", justify="left")
        self.project_history.grid(row=9, column=0, sticky="w")

        activity = ttk.Frame(shell)
        activity.grid(row=2, column=0, sticky="ew", pady=(13, 0))
        activity.columnconfigure(0, weight=1)
        self.status = ttk.Label(activity, text="Ready", style="muted.Status.TLabel", wraplength=700)
        self.status.grid(row=0, column=0, sticky="w")
        self.log_btn = self.button(activity, "Show log", self.toggle_log, lock=False)
        self.log_btn.grid(row=0, column=1, padx=(8, 7))
        self.button(activity, "Open logs", self.open_logs, lock=False).grid(row=0, column=2)
        self.phases = ttk.Label(activity, text="Preview your plan, or scan projects to select dependencies.", style="Meta.TLabel", wraplength=850)
        self.phases.grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 7))
        self.progress = ttk.Progressbar(activity, mode="indeterminate")
        self.progress.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.log_frame = ttk.Frame(shell)
        self.log_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.log_frame.columnconfigure(0, weight=1)
        self.output = tk.Text(self.log_frame, font=("Consolas", 10), wrap="word", height=5, relief="flat",
                              padx=10, pady=8, state="disabled", highlightthickness=1)
        self.output.grid(row=0, column=0, sticky="ew")
        logs_scroll = ttk.Scrollbar(self.log_frame, orient="vertical", command=self.output.yview)
        logs_scroll.grid(row=0, column=1, sticky="ns")
        self.output.configure(yscrollcommand=logs_scroll.set)
        self.log_frame.grid_remove()
        self.paint_log()
        self.append("Ready. Internet access is required for installation. Review source and license terms.\n")

    def paint_log(self):
        c = self.c
        self.output.configure(background=c["surface"], foreground=c["text"], insertbackground=c["text"],
                              selectbackground=c["selection"], selectforeground=c["text"],
                              highlightbackground=c["line"], highlightcolor=c["focus"])

    def toggle_theme(self):
        self.theme = "dark" if self.theme == "light" else "light"
        self.c = apply_styles(self.window, self.root, self.theme)
        self.theme_btn.configure(text="Light mode" if self.theme == "dark" else "Dark mode")
        self.paint_log()
        self.paint_rows()
        self.persist()

    def persist(self):
        try:
            write_preferences(self.prefs, self.theme, self.folder.get().strip())
        except OSError:
            pass  # Convenience only; never prevent an operation due to preference storage.

    def profile_summary(self, *_):
        groups = set(self.manifest["profiles"][self.profile.get()])
        packages = [p for p in self.manifest["packages"] if groups.intersection(p["profiles"])]
        self.package_text.configure(text=f"{len(packages)} WinGet packages\n" +
            ("Git, Python, Node.js, build tools, Docker, FFmpeg and more." if self.profile.get() == "Full"
             else ", ".join(p["name"].split(" + ")[0] for p in packages[:5]) + (", …" if len(packages) > 5 else "")))
        versions = self.manifest["managed_python"] + (self.manifest["optional_legacy_python"] if self.flags["legacy"].get() else [])
        self.runtime_text.configure(text="Managed Python: " + ", ".join(versions) +
             "\npnpm " + self.manifest["pnpm_version"] +
             (" · GF 3.12 / RGL" if self.profile.get() == "Full" else "") +
             "\n\nExisting tools are preserved. Restart if required.")

    def refresh_history(self):
        label, role = verify_snapshot(self.logs)
        self.verification.configure(text=label, style=f"{role}.SurfaceStatus.TLabel")
        label, _ = project_snapshot(self.logs, self.folder.get().strip())
        self.project_history.configure(text=label)

    def browse(self):
        if self.busy:
            return
        path = filedialog.askdirectory(parent=self.window, title="Choose trusted source repositories",
                                       initialdir=self.folder.get() or str(self.root.parent))
        if path:
            self.folder.set(path)
            self.persist()

    def settings_key(self):
        root = Path(self.folder.get().strip()).resolve()
        if not self.folder.get().strip() or not root.is_dir() or root == Path(root.anchor):
            raise ValueError("Choose an existing source folder, not a drive root.")
        return (str(root), self.flags["unlocked"].get(), self.flags["scripts"].get(), self.flags["references"].get())

    def invalidate(self, *_):
        self.scan_settings = None
        self.state.reset()
        self.refresh()
        self.detail.configure(text="Scan examines local manifests without installing anything.")
        if self.history_timer is not None:
            self.window.after_cancel(self.history_timer)
        self.history_timer = self.window.after(300, self.deferred_history)

    def deferred_history(self):
        self.history_timer = None
        self.refresh_history()

    def schedule_filter(self, *_):
        if self.filter_timer is not None:
            self.window.after_cancel(self.filter_timer)
        self.filter_timer = self.window.after(120, self.run_filter)

    def run_filter(self):
        self.filter_timer = None
        self.refresh()

    def paint_rows(self):
        self.tree.tag_configure("ready", foreground=self.c["status"]["success"])
        self.tree.tag_configure("manual", foreground=self.c["muted"])

    def refresh(self):
        selected = self.tree.selection()
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self.job_index = {j.id: j for j in self.state.jobs}
        root = Path(self.scan_settings[0]) if self.scan_settings else None
        visible = list(self.state.visible(self.query.get(), self.scope.get()))
        for j in visible:
            try:
                rel = str(Path(j.path).relative_to(root)) if root else j.path
            except ValueError:
                rel = j.path
            if rel == ".":
                rel = "(root)"
            pick = "✓" if j.id in self.state.chosen else "□" if j.status == "ready" else "—"
            manager = j.ecosystem.replace("javascript/", "").replace("python/", "py/")
            self.tree.insert("", "end", iid=j.id, values=(pick, rel, manager, j.status.title()),
                             tags=("ready" if j.status == "ready" else "manual",))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
            self.tree.focus(selected[0])
        self.paint_rows()
        self.row_detail()
        ready, total = len(self.state.ready_ids), len(self.state.jobs)
        self.summary.configure(text=(f"{ready} ready  ·  {total-ready} manual  ·  {len(self.state.chosen)} selected"
                                     if self.scan_settings else "Choose a trusted source folder, then scan."))
        self.visible_count.configure(text=f"{len(visible)} shown")
        self.update_controls()

    def update_controls(self):
        for control in self.controls:
            control.state(["disabled"] if self.busy else ["!disabled"])
        if not self.busy:
            for button, enabled in ((self.restore_btn, bool(self.state.chosen)), (self.clear_btn, bool(self.state.chosen)),
                                    (self.all_btn, bool(self.state.ready_ids - self.state.chosen))):
                button.state(["!disabled"] if enabled else ["disabled"])

    def select_all(self):
        if not self.busy:
            self.state.select_ready()
            self.refresh()

    def clear_selection(self):
        if not self.busy:
            self.state.clear()
            self.refresh()

    def click_row(self, event):
        if not self.busy and self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) == "#1":
            self.toggle_job(self.tree.identify_row(event.y))

    def key_toggle(self, _event):
        if not self.busy and self.tree.selection():
            self.toggle_job(self.tree.selection()[0])
        return "break"

    def toggle_job(self, identity):
        if self.state.toggle(identity):
            # One cell update in the common case; avoid rebuilding hundreds of rows.
            if self.scope.get() == "Selected":
                self.refresh()
            else:
                self.tree.set(identity, "pick", "✓" if identity in self.state.chosen else "□")
                ready, total = len(self.state.ready_ids), len(self.state.jobs)
                self.summary.configure(text=f"{ready} ready  ·  {total-ready} manual  ·  {len(self.state.chosen)} selected")
                self.update_controls()

    def row_detail(self, _event=None):
        current = self.tree.selection()
        j = self.job_index.get(current[0]) if current else None
        self.details_btn.state(["!disabled"] if j else ["disabled"])
        if j:
            self.detail.configure(text=f"{j.ecosystem} · platform: {j.platform} — {j.reason}")
        elif self.scan_settings:
            self.detail.configure(text="Select a row for details. Check Use or press Space to choose a ready task.")

    def double_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) != "#1":
            self.task_details()

    def task_details(self):
        selected = self.tree.selection()
        j = self.job_index.get(selected[0]) if selected else None
        if not j:
            return
        pop = tk.Toplevel(self.window)
        pop.title("Task details")
        pop.transient(self.window)
        pop.configure(background=self.c["canvas"])
        pop.geometry("660x340")
        pop.minsize(430, 250)
        frame = ttk.Frame(pop, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"{j.ecosystem} · {j.status.title()}", style="Header.TLabel").pack(anchor="w")
        text = tk.Text(frame, wrap="word", height=9, padx=10, pady=10, relief="flat",
                       background=self.c["surface"], foreground=self.c["text"], font=("Consolas", 10),
                       selectbackground=self.c["selection"], selectforeground=self.c["text"])
        text.pack(fill="both", expand=True, pady=10)
        commands = "\n".join(subprocess.list2cmdline(cmd) for cmd in j.commands) or "(No automatic command)"
        text.insert("1.0", f"Path: {j.path}\nPlatform: {j.platform}\nReason: {j.reason}\n\nCurrent plan (rechecked before apply):\n{commands}")
        text.configure(state="disabled")
        ttk.Button(frame, text="Close", command=pop.destroy).pack(anchor="e")
        pop.bind("<Escape>", lambda e: pop.destroy())
        pop.grab_set()
        pop.focus_set()

    def advanced(self):
        if self.busy:
            return
        pop = tk.Toplevel(self.window)
        pop.title("Settings")
        pop.transient(self.window)
        pop.configure(background=self.c["canvas"])
        pop.resizable(False, False)
        frame = ttk.Frame(pop, padding=22)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Advanced options", style="Header.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Label(frame, text="Disabled by default. Changes to scanning rules clear the reviewed selection.",
                  wraplength=490, style="Meta.TLabel").pack(anchor="w", pady=(0, 14))
        temp = {key: tk.BooleanVar(value=self.flags[key].get()) for key, _, _ in OPTIONS}
        for key, label, hint in OPTIONS:
            row = ttk.Frame(frame, padding=(10, 6), style="Surface.TFrame")
            row.pack(fill="x", pady=(0, 5))
            ttk.Checkbutton(row, text=label, variable=temp[key]).pack(anchor="w")
            ttk.Label(row, text=hint, wraplength=460, justify="left", style="SurfaceMeta.TLabel").pack(anchor="w", padx=(25, 0), pady=(1, 4))
        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(10, 0))
        def apply():
            for key, _label, _hint in OPTIONS:
                if self.flags[key].get() != temp[key].get():
                    self.flags[key].set(temp[key].get())
            pop.destroy()
            n = sum(v.get() for v in self.flags.values())
            self.advanced_btn.configure(text=f"Settings ({n})" if n else "Settings")
        ttk.Button(actions, text="Apply", command=apply, style="Primary.TButton").pack(side="right")
        ttk.Button(actions, text="Cancel", command=pop.destroy).pack(side="right", padx=8)
        def reset():
            for var in temp.values():
                var.set(False)
        ttk.Button(actions, text="Reset", command=reset).pack(side="left")
        pop.bind("<Escape>", lambda e: pop.destroy())
        pop.grab_set()
        pop.focus_set()

    def set_status(self, label, role="muted"):
        self.last_status_role = role
        self.status.configure(text=label, style=f"{role}.Status.TLabel")

    def set_busy(self, busy):
        self.busy = busy
        self.update_controls()
        if busy:
            self.progress.start(18)
        else:
            self.progress.stop()
            self.progress.configure(value=0)

    def scan(self):
        if self.busy:
            return
        try:
            settings = self.settings_key()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Project folder", str(exc), parent=self.window)
            return
        self.set_busy(True)
        self.set_status("Scanning local manifests…", "info")
        self.phases.configure(text="Read-only discovery. No dependencies are installed.")
        self.persist()
        def worker():
            try:
                jobs = koa_projects.discover(Path(settings[0]), *settings[1:])
                self.events.put(("scan", (settings, jobs, "")))
            except Exception as exc:
                self.events.put(("scan", (settings, [], str(exc))))
        threading.Thread(target=worker, daemon=True).start()

    def save_selection(self):
        if self.scan_settings != self.settings_key() or not self.state.chosen:
            raise ValueError("Scan the folder and select at least one ready task.")
        self.logs.mkdir(exist_ok=True)
        path = self.logs / f"selection-{uuid4().hex}.json"
        with path.open("x", encoding="utf-8") as f:
            json.dump({"schema_version": 1, "root": self.scan_settings[0], "ids": sorted(self.state.chosen)}, f, indent=2)
        return str(path)

    def retry(self):
        if self.busy:
            return
        path = filedialog.askopenfilename(parent=self.window, title="Choose a previous project apply report",
                                         initialdir=str(self.logs if self.logs.exists() else self.root),
                                         filetypes=[("JSON project report", "*.json")])
        if not path:
            return
        try:
            report = koa_projects.read_json(Path(path))
            root = Path(report["root"]).resolve()
            if not root.is_dir() or root == Path(root.anchor):
                raise ValueError("Report root is not an available project folder.")
            ids = koa_projects.failed_ids(root, Path(path))
            if not ids:
                messagebox.showinfo("Retry", "No failed tasks in this report.", parent=self.window)
                return
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Retry report", str(exc), parent=self.window)
            return
        self.start("projects", retry_report=path, retry_root=str(root), retry_count=len(ids))

    def start(self, action, retry_report="", retry_root="", retry_count=0):
        if self.busy:
            return
        project_root = selection_file = ""
        try:
            if retry_report:
                project_root = retry_root
            elif action in ("install", "projects") and self.state.chosen:
                if self.scan_settings != self.settings_key():
                    raise ValueError("Scan again after changing project settings.")
                project_root = self.scan_settings[0]
            elif action == "projects":
                raise ValueError("Select at least one ready task.")
            count = retry_count if retry_report else len(self.state.chosen)
            if action in ("install", "projects"):
                if action == "install":
                    summary = f"Install and verify the {self.profile.get()} workstation profile?"
                    summary += f"\n\n{count} selected project tasks will also be restored." if project_root else "\n\nWorkstation only. No project tasks are selected."
                    summary += "\n\nDownloads use package sources and accept third-party package license agreements. Elevation prompts or a restart may occur. Review Docker licensing if included."
                elif retry_report:
                    summary = f"Retry {count} failed tasks from the selected report?\n\n{project_root}\n\nCurrent manifests will be rescanned; excluded or unsupported tasks will not be forced. No system tools will be installed."
                else:
                    summary = f"Restore {count} selected tasks only?\n\n{project_root}\n\nNo system tools will be installed."
                if project_root:
                    summary += "\n\nOnly use trusted repositories. Local .venv/node_modules may be rebuilt; build backends may execute code."
                    if self.flags["unlocked"].get():
                        summary += "\nUnlocked resolution may modify lockfiles."
                    if self.flags["scripts"].get():
                        summary += "\nJavaScript lifecycle scripts may execute code."
                    if self.flags["audit"].get():
                        summary += "\nAudit sends dependency metadata to configured registries, without fixes."
                if not messagebox.askyesno("Confirm operation", summary, parent=self.window):
                    return
            if project_root and not retry_report:
                selection_file = self.save_selection()
            commands = self.build_commands(action, self.profile.get(), project_root,
                       self.flags["legacy"].get(), self.flags["unlocked"].get(), self.flags["scripts"].get(),
                       self.flags["docker"].get(), selection_file, retry_report, self.flags["audit"].get(),
                       self.flags["references"].get())
        except (OSError, ValueError) as exc:
            messagebox.showerror("Cannot start", str(exc), parent=self.window)
            return
        if retry_report:
            self.folder.set(retry_root)
        self.persist()
        self.phase_rows = []
        self.set_busy(True)
        self.set_status("Checking PowerShell policy…", "info")
        self.phases.configure(text="Waiting for script trust preflight.")
        self.append("\n" + "─" * 52 + "\n")
        if action == "plan":
            self.show_log()
        threading.Thread(target=self.worker, args=(commands,), daemon=True).start()

    def request_unblock(self, files):
        event = threading.Event()
        answer = {"confirmed": False}
        self.events.put(("unblock", (files, event, answer)))
        event.wait()
        return answer["confirmed"]

    def worker(self, commands):
        phases, error, cancelled = [], "", False
        def emit(message, receipt):
            if receipt:
                receipt.write(message)
                receipt.flush()
            self.events.put(("line", message))
        try:
            self.logs.mkdir(exist_ok=True)
            logfile = self.logs / f"launcher-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.log"
            with logfile.open("x", encoding="utf-8") as receipt:
                emit(f"Launcher log: {logfile}\n", receipt)
                try:
                    ready, preflight = self.prepare_scripts(self.request_unblock)
                    emit(preflight + "\n", receipt)
                    if not ready:
                        cancelled = True
                    else:
                        env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
                        for i, (label, command) in enumerate(commands, start=1):
                            self.events.put(("phase", (i, len(commands), label)))
                            emit(f"\n--- {label} ---\n", receipt)
                            with subprocess.Popen(command, cwd=self.root, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
                                for raw in proc.stdout:
                                    emit(self.decode_output(raw), receipt)
                                code = proc.wait()
                            phases.append({"label": label, "exit_code": code})
                            emit(f"Exit code: {code}\n", receipt)
                            self.events.put(("result", phases[-1]))
                except Exception as exc:
                    error = str(exc)
                    emit(f"Operation interrupted: {error}\n", receipt)
                label, _ = operation_status(phases, error, cancelled)
                emit(f"\n{label}. Review the full log and any pending manual steps.\n", receipt)
        except Exception as exc:
            error = str(exc)
            self.events.put(("line", f"Unable to open or write operation log: {error}\n"))
        finally:
            self.events.put(("done", (phases, error, cancelled)))

    def append(self, message):
        if not message:
            return
        at_end = self.output.yview()[1] >= 0.999
        self.output.configure(state="normal")
        self.output.insert("end", message)
        end_line = int(self.output.index("end-1c").split(".")[0])
        if end_line > 2500:
            self.output.delete("1.0", f"{end_line-2500+1}.0")
        self.output.configure(state="disabled")
        if at_end:
            self.output.see("end")

    def show_log(self):
        if not self.log_visible:
            self.log_visible = True
            self.log_frame.grid()
            self.log_btn.configure(text="Hide log")
            self.output.see("end")

    def toggle_log(self):
        if self.log_visible:
            self.log_visible = False
            self.log_frame.grid_remove()
            self.log_btn.configure(text="Show log")
        else:
            self.show_log()

    def open_logs(self):
        try:
            self.logs.mkdir(exist_ok=True)
            os.startfile(str(self.logs))
        except (OSError, AttributeError) as exc:
            messagebox.showerror("Logs", str(exc), parent=self.window)

    def drain(self):
        buffer = []
        def flush():
            if buffer:
                self.append("".join(buffer))
                buffer.clear()
        for _ in range(250):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                buffer.append(value)
                continue
            flush()
            if kind == "unblock":
                files, event, answer = value
                try:
                    answer["confirmed"] = messagebox.askyesno("Downloaded scripts",
                        "Windows marked these pack scripts as downloaded from the Internet:\n\n"
                        + "\n".join(files) + "\n\nOnly continue after reviewing and trusting this repository. "
                        "Remove the Internet marker from these scripts only? No permanent execution-policy change will be made.",
                        parent=self.window)
                finally:
                    event.set()
            elif kind == "scan":
                settings, jobs, error = value
                self.set_busy(False)
                if error:
                    self.invalidate()
                    self.set_status("Scan failed", "danger")
                    self.phases.configure(text="No dependencies were installed.")
                    self.append(f"Scan failed: {error}\n")
                    self.show_log()
                else:
                    if self.scan_settings != settings:
                        self.state.reset()
                    self.scan_settings = settings
                    self.state.replace(jobs)
                    self.refresh()
                    self.row_detail()
                    self.set_status("Scan complete", "success")
                    self.phases.configure(text="Review ready tasks before restoring. Manual tasks require separate action.")
                    self.append(f"Scan complete: {len(jobs)} tasks. No installs started.\n")
                    self.refresh_history()
            elif kind == "phase":
                index, total, label = value
                self.set_status(f"{label}  ·  {index} of {total}", "info")
                self.phases.configure(text=self.phase_summary() or "Running… Keep the launcher open; watch for Windows prompts.")
            elif kind == "result":
                self.phase_rows.append(value)
                self.phases.configure(text=self.phase_summary())
            elif kind == "done":
                phases, error, cancelled = value
                self.set_busy(False)
                label, role = operation_status(phases, error, cancelled)
                self.set_status(label, role)
                self.phases.configure(text=self.phase_summary() or ("No commands started." if cancelled else "See the log for details."))
                self.refresh_history()
                if error or role in ("danger", "warning") and not cancelled:
                    self.show_log()
        flush()
        self.window.after(80, self.drain)

    def phase_summary(self):
        return "  ·  ".join(f"{p['label']}: {phase_status(p['exit_code'])[0]} ({p['exit_code']})" for p in self.phase_rows)

    def close(self):
        if self.busy:
            messagebox.showinfo("Operation running", "Wait until the current task finishes. Closing could interrupt installers.", parent=self.window)
            return
        self.persist()
        self.window.destroy()
