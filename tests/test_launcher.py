"""Headless verification of launcher dispatch; does not install anything."""
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("koa_launcher", str(ROOT / "Launcher.pyw"))
spec = importlib.util.spec_from_loader(loader.name, loader)
launcher = importlib.util.module_from_spec(spec)
loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def test_full_install_then_verify(self):
        jobs = launcher.build_commands("install", "Full")
        self.assertEqual(len(jobs), 2)
        install, verify = (job[1] for job in jobs)
        self.assertIn("-InstallGF", install)
        self.assertIn("-IncludeGF", verify)
        self.assertIn("-Yes", install)
        self.assertNotIn("-ProjectRoot", install)
        self.assertNotIn("-AllowUnlocked", install)
        self.assertNotIn("-AllowProjectScripts", install)
        self.assertIn("RemoteSigned", install)
        self.assertNotIn("Bypass", install)

    def test_core_and_optional_flags(self):
        with tempfile.TemporaryDirectory(prefix="koa test ") as folder:
            jobs = launcher.build_commands("install", "Core", folder, True, True, True, True)
            install, verify = (job[1] for job in jobs)
            self.assertNotIn("-InstallGF", install)
            self.assertNotIn("-IncludeGF", verify)
            self.assertEqual(install[install.index("-ProjectRoot")+1], str(Path(folder).resolve()))
            for flag in ("-LegacyPython", "-AllowUnlocked", "-AllowProjectScripts"):
                self.assertIn(flag, install)
            self.assertIn("-LegacyPython", verify)
            self.assertIn("-CheckDockerEngine", verify)

    def test_plan_read_only_and_project_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            jobs = launcher.build_commands("plan", "Full", folder)
            self.assertEqual(len(jobs), 2)
            self.assertIn("-Plan", jobs[0][1])
            self.assertNotIn("-Yes", jobs[0][1])
            self.assertNotIn("--apply", jobs[1][1])

    def test_verify_does_not_install(self):
        jobs = launcher.build_commands("verify", "Full")
        self.assertEqual(len(jobs), 1)
        self.assertTrue(any(x.endswith("Verify.ps1") for x in jobs[0][1]))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            launcher.build_commands("install", "unknown")
        with self.assertRaises(ValueError):
            launcher.build_commands("install", "Full", str(Path.cwd().anchor))
        with self.assertRaises(ValueError):
            launcher.build_commands("invalid", "Full")

    def test_bootstrap_paths_and_gf_asset(self):
        self.assertTrue((ROOT / "START.cmd").is_file())
        self.assertTrue((ROOT / "tools/Start-Launcher.ps1").is_file())
        script = (ROOT / "tools/Install-GF.ps1").read_text()
        self.assertIn(r"^gf-3\.12-windows\.zip$", script)
        self.assertNotIn(r"gf-3\.12-bin-windows\.zip", script)
        self.assertIn("SHA256 mismatch", script)


    def test_policy_preflight_scoped_and_read_only_by_default(self):
        read_cmd = launcher.policy_command()
        write_cmd = launcher.policy_command(True)
        self.assertNotIn("Unblock-File", read_cmd[-1])
        self.assertIn("Unblock-File -LiteralPath", write_cmd[-1])
        self.assertNotIn("Set-ExecutionPolicy", write_cmd[-1])
        self.assertIn("RemoteSigned", write_cmd)
        self.assertNotIn("-Recurse", write_cmd[-1])
        for name in launcher.PACK_SCRIPTS:
            self.assertIn("'" + name + "'", write_cmd[-1])

    def test_policy_result_with_extra_warning(self):
        completed = subprocess.CompletedProcess([], 0, 'Warning\nKOA_POLICY_JSON:{"policy":"RemoteSigned","blocked":["Install.ps1"]}\n')
        with patch.object(launcher.subprocess, "run", return_value=completed):
            data = launcher.inspect_policy()
        self.assertEqual(data["blocked"], ["Install.ps1"])
        completed = subprocess.CompletedProcess([], 0, 'KOA_POLICY_JSON:{"policy":"RemoteSigned","blocked":["other.ps1"]}\n')
        with patch.object(launcher.subprocess, "run", return_value=completed):
            with self.assertRaises(RuntimeError):
                launcher.inspect_policy()

    def test_preflight_already_unblocked(self):
        confirm = Mock(return_value=False)
        with patch.object(launcher, "inspect_policy", return_value={"policy": "RemoteSigned", "blocked": []}) as inspect:
            ready, _ = launcher.prepare_pack_scripts(confirm)
        self.assertTrue(ready)
        confirm.assert_not_called()
        inspect.assert_called_once_with()

    def test_preflight_declined(self):
        confirm = Mock(return_value=False)
        state = {"policy": "RemoteSigned", "blocked": ["Install.ps1"]}
        with patch.object(launcher, "inspect_policy", return_value=state) as inspect:
            ready, _ = launcher.prepare_pack_scripts(confirm)
        self.assertFalse(ready)
        confirm.assert_called_once_with(["Install.ps1"])
        inspect.assert_called_once_with()

    def test_preflight_accepted_and_rechecked(self):
        confirm = Mock(return_value=True)
        states = [{"policy": "RemoteSigned", "blocked": ["Install.ps1", "Verify.ps1"]},
                  {"policy": "RemoteSigned", "blocked": []}]
        with patch.object(launcher, "inspect_policy", side_effect=states) as inspect:
            ready, _ = launcher.prepare_pack_scripts(confirm)
        self.assertTrue(ready)
        self.assertEqual(inspect.call_count, 2)
        inspect.assert_called_with(unblock=True)

    def test_preflight_group_policy_refused(self):
        confirm = Mock(return_value=True)
        with patch.object(launcher, "inspect_policy", return_value={"policy": "AllSigned", "blocked": ["Verify.ps1"]}):
            with self.assertRaisesRegex(RuntimeError, "AllSigned"):
                launcher.prepare_pack_scripts(confirm)
        confirm.assert_not_called()

    def test_preflight_failed_unblock_refused(self):
        state = {"policy": "RemoteSigned", "blocked": ["Install.ps1"]}
        with patch.object(launcher, "inspect_policy", return_value=state):
            with self.assertRaisesRegex(RuntimeError, "remain blocked"):
                launcher.prepare_pack_scripts(lambda _: True)

    def test_project_only_dispatch_and_audit(self):
        with tempfile.TemporaryDirectory() as folder:
            jobs=launcher.build_commands("projects","Full",folder,selection_file="selection.json",audit_projects=True)
            self.assertEqual(len(jobs),1)
            args=jobs[0][1]
            self.assertIn("-ProjectOnly",args)
            self.assertNotIn("-InstallGF",args)
            self.assertIn("-SelectionFile",args)
            self.assertIn("-AuditProjects",args)
            self.assertNotIn("-RetryReport",args)

    def test_retry_dispatch_does_not_install_system(self):
        with tempfile.TemporaryDirectory() as folder:
            args=launcher.build_commands("projects","Core",folder,retry_report="projects.json")[0][1]
            self.assertIn("-RetryReport",args)
            self.assertIn("-ProjectOnly",args)
            with self.assertRaises(ValueError):
                launcher.build_commands("projects","Core",folder,selection_file="a",retry_report="b")


if __name__ == "__main__":
    unittest.main()
