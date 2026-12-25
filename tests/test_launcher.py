"""Headless verification of launcher dispatch; does not install anything."""
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
