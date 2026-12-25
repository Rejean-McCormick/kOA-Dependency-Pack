"""Pure state for the native launcher. No UI calls or installation side effects."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import json
from typing import Any


@dataclass
class Selection:
    jobs: list[Any] = field(default_factory=list)
    chosen: set[str] = field(default_factory=set)

    def replace(self, jobs):
        self.jobs = sorted(jobs, key=lambda j: (j.status != "ready", j.path.casefold(), j.ecosystem))
        self.chosen.intersection_update(self.ready_ids)

    @property
    def ready_ids(self):
        return {j.id for j in self.jobs if j.status == "ready"}

    def clear(self):
        self.chosen.clear()

    def reset(self):
        self.jobs.clear()
        self.chosen.clear()

    def select_ready(self):
        self.chosen = self.ready_ids

    def toggle(self, identity):
        if identity not in self.ready_ids:
            return False
        if identity in self.chosen:
            self.chosen.remove(identity)
        else:
            self.chosen.add(identity)
        return True

    def visible(self, query="", scope="All tasks"):
        query = query.casefold().strip()
        for job in self.jobs:
            if scope == "Ready" and job.status != "ready":
                continue
            if scope == "Manual" and job.status == "ready":
                continue
            if scope == "Selected" and job.id not in self.chosen:
                continue
            haystack = " ".join((job.path, job.ecosystem, job.platform, job.status, job.reason)).casefold()
            if query and query not in haystack:
                continue
            yield job


def phase_status(code: int) -> tuple[str, str]:
    if code == 0:
        return "Completed", "success"
    if code == 2:
        return "Completed with pending steps", "warning"
    return "Failed", "danger"


def operation_status(phases: list[dict], error: str = "", cancelled: bool = False) -> tuple[str, str]:
    if cancelled:
        return "Cancelled — no commands started", "warning"
    if error:
        return "Operation interrupted" if phases else "Could not start", "danger"
    if not phases:
        return "No operation executed", "warning"
    codes = [p["exit_code"] for p in phases]
    if any(code not in (0, 2) for code in codes):
        return "Some steps failed", "danger"
    if any(code == 2 for code in codes):
        return "Completed with pending steps", "warning"
    return "Completed", "success"


def latest_report(base: Path, pattern: str) -> Path | None:
    try:
        candidates = [p for p in base.glob(pattern) if p.is_file() and not p.is_symlink()]
        return max(candidates, key=lambda p: p.stat().st_mtime, default=None)
    except OSError:
        return None


def time_label(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")


def verify_snapshot(logs: Path) -> tuple[str, str]:
    """Historical probes, not a claim that the current workstation remains verified."""
    path = latest_report(logs, "verify-*/results.json")
    if not path:
        return "No local verification recorded yet.", "muted"
    try:
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list) or not rows or any(not isinstance(r, dict) for r in rows):
            raise ValueError("Invalid verification report")
        failed = sum(type(r.get("exit_code")) is int and r["exit_code"] != 0 for r in rows)
        passed = sum(type(r.get("exit_code")) is int and r["exit_code"] == 0 for r in rows)
        manual = len(rows) - passed - failed
        return (f"Last local verification · {time_label(path)}\n"
                f"{passed} passed · {failed} failed · {manual} manual",
                "danger" if failed else "warning" if manual else "success")
    except (OSError, ValueError, TypeError):
        return "Latest verification report could not be read.", "warning"


def project_snapshot(logs: Path, root: str = "") -> tuple[str, Path | None]:
    path = latest_report(logs, "install-*/projects.json")
    if not path:
        return "No project restoration report yet.", None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if data.get("mode") != "apply" or not isinstance(data.get("counts"), dict):
            raise ValueError("Invalid project report")
        counts = data["counts"]
        for key in ("completed", "failed", "manual"):
            if type(counts.get(key)) is not int or counts[key] < 0:
                raise ValueError("Invalid counts")
        same = root and Path(root).resolve() == Path(data["root"]).resolve()
        label = "Last restore for this folder" if same else "Latest local restore (historical)"
        return (f"{label} · {time_label(path)}\n"
                f"{counts['completed']} completed · {counts['failed']} failed · {counts['manual']} manual", path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return "Latest project report could not be read.", None


def read_preferences(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        theme = data.get("theme")
        folder = data.get("folder", "")
        if not isinstance(folder, str) or (folder and not Path(folder).is_dir()):
            folder = ""
        return {"theme": theme if theme in ("light", "dark") else "light", "folder": folder}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"theme": "light", "folder": ""}


def write_preferences(path: Path, theme: str, folder: str):
    """Persist convenience only; never trust/selection, automatic approval or advanced opt-ins."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # No other preference data is copied from a previous file.
    with path.open("w", encoding="utf-8") as f:
        json.dump({"theme": theme, "folder": folder}, f, indent=2)
