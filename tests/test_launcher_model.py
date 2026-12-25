"""State, semantic tokens and asynchronous execution; no real installs."""
import json
from pathlib import Path
import queue
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tools.koa_projects import Job
from tools.launcher_model import (Selection, operation_status, phase_status, project_snapshot,
                                  verify_snapshot, read_preferences, write_preferences)

ROOT = Path(__file__).resolve().parents[1]


def job(name, status="ready", manager="python/uv", platform="any"):
    return Job(name, manager, status, "Missing lock" if status == "manual" else "Locked",
               id=name, platform=platform)


class ModelTests(unittest.TestCase):
    def test_selection_filters_independent(self):
        selection = Selection()
        selection.replace([job("b"), job("a", "manual"), job("c", manager="javascript/npm")])
        selection.select_ready()
        self.assertEqual(selection.chosen, {"b", "c"})
        self.assertEqual([j.id for j in selection.visible("npm", "Ready")], ["c"])
        self.assertEqual([j.id for j in selection.visible("missing", "Manual")], ["a"])
        self.assertEqual([j.id for j in selection.visible("", "Selected")], ["b", "c"])
        self.assertFalse(selection.toggle("a"))
        self.assertTrue(selection.toggle("c"))
        self.assertEqual(selection.chosen, {"b"})

    def test_rescan_prunes_invalid_selection(self):
        state = Selection()
        state.replace([job("a"), job("b")])
        state.select_ready()
        state.replace([job("a", "manual"), job("c")])
        self.assertFalse(state.chosen)
        self.assertEqual(state.ready_ids, {"c"})
        state.reset()
        self.assertEqual(state.jobs, [])
        self.assertFalse(state.chosen)

    def test_actual_exit_statuses(self):
        self.assertEqual(phase_status(2)[1], "warning")
        self.assertEqual(operation_status([{"exit_code": 1}, {"exit_code": 0}])[1], "danger")
        self.assertEqual(operation_status([{"exit_code": 2}, {"exit_code": 0}])[1], "warning")
        self.assertEqual(operation_status([{"exit_code": 0}])[1], "success")
        self.assertEqual(operation_status([], cancelled=True)[1], "warning")
        self.assertEqual(operation_status([], error="denied")[1], "danger")
        self.assertEqual(operation_status([{"exit_code": 0}], error="interrupted")[1], "danger")

    def test_verification_report_is_historical(self):
        with TemporaryDirectory() as d:
            logs = Path(d)
            self.assertEqual(verify_snapshot(logs)[1], "muted")
            report = logs / "verify-test" / "results.json"
            report.parent.mkdir()
            report.write_text(json.dumps([{"exit_code":0}, {"exit_code":1}, {"exit_code":None}]), encoding="utf-8-sig")
            label, role = verify_snapshot(logs)
            self.assertIn("Last local verification", label)
            self.assertIn("1 passed · 1 failed · 1 manual", label)
            self.assertEqual(role, "danger")
            report.write_text("{}", encoding="utf-8")
            self.assertEqual(verify_snapshot(logs)[1], "warning")

    def test_project_report_and_folder(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            report = root / "logs" / "install-test" / "projects.json"
            report.parent.mkdir(parents=True)
            report.write_text(json.dumps({"mode": "apply", "root": str(root),
                "counts": {"completed": 54, "failed": 5, "manual": 310}}))
            label, found = project_snapshot(root / "logs", str(root))
            self.assertEqual(found, report)
            self.assertIn("Last restore for this folder", label)
            self.assertIn("54 completed · 5 failed · 310 manual", label)
            self.assertIn("historical", project_snapshot(root / "logs", str(root / "other"))[0])

    def test_preferences_do_not_store_trust_flags(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "prefs.json"
            p.write_text(json.dumps({"theme": "dark", "folder": d, "scripts": True, "selection": ["a"]}))
            self.assertEqual(read_preferences(p), {"theme": "dark", "folder": d})
            write_preferences(p, "light", d)
            self.assertEqual(json.loads(p.read_text()), {"theme": "light", "folder": d})
            p.write_text('{"theme":"unknown","folder":4}')
            self.assertEqual(read_preferences(p), {"theme":"light","folder":""})

    def test_semantic_tokens(self):
        from tools.facet_ui import colors
        registry = json.loads((ROOT / "assets/appearance.json").read_text())
        light, dark = colors(ROOT, "light"), colors(ROOT, "dark")
        self.assertEqual(light["brand"], registry["brand"]["primary"])
        self.assertEqual(light["focus"], registry["brand"]["primary"])
        self.assertEqual(dark["focus"], registry["brand"]["focusOnDark"])
        self.assertEqual(dark["status"], registry["themes"]["dark"]["status"])
        self.assertNotEqual(light["surface"], dark["surface"])


class WorkerTests(unittest.TestCase):
    def setup_worker(self, folder, ready=True):
        try:
            from tools.launcher_ui import Launcher
        except ImportError as exc:
            self.skipTest(f"Tkinter unavailable: {exc}")
        app = Launcher.__new__(Launcher)
        app.root = Path(folder)
        app.logs = app.root / "logs"
        app.events = queue.Queue()
        app.prepare_scripts = Mock(return_value=(ready, "Preflight"))
        app.decode_output = lambda raw: raw.decode()
        return app

    def test_worker_cancel_never_starts_commands(self):
        with TemporaryDirectory() as d:
            app = self.setup_worker(d, False)
            with patch("tools.launcher_ui.subprocess.Popen") as popen:
                app.worker([("install", ["not-a-command"])])
                popen.assert_not_called()
            events = list(app.events.queue)
            self.assertEqual(events[-1], ("done", ([], "", True)))
            self.assertEqual(len(list(app.logs.glob("launcher-*.log"))), 1)

    def test_worker_retains_each_phase_and_full_log(self):
        with TemporaryDirectory() as d:
            app = self.setup_worker(d)
            first, second = Mock(), Mock()
            first.stdout, second.stdout = [b"install failed\n"], [b"verify passed\n"]
            first.wait.return_value, second.wait.return_value = 1, 0
            from contextlib import nullcontext
            with patch("tools.launcher_ui.subprocess.Popen", side_effect=[nullcontext(first), nullcontext(second)]):
                app.worker([("install", ["not-a-command"]), ("verify", ["not-a-command"])])
            events = list(app.events.queue)
            phases, error, cancelled = events[-1][1]
            self.assertEqual([p["exit_code"] for p in phases], [1, 0])
            self.assertFalse(error or cancelled)
            receipt, = app.logs.glob("launcher-*.log")
            output = receipt.read_text()
            self.assertIn("install failed", output)
            self.assertIn("verify passed", output)
            self.assertIn("Some steps failed", output)


if __name__ == "__main__":
    unittest.main()
