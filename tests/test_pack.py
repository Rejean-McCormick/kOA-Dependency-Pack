from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("koa_projects", ROOT / "tools" / "koa_projects.py")
kp = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = kp
spec.loader.exec_module(kp)


class ManifestTests(unittest.TestCase):
    def test_manifest_ids_and_profiles(self):
        config = json.loads((ROOT / "manifests/workstation.windows.json").read_text())
        ids = [p["id"].casefold() for p in config["packages"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(config["profiles"]["Full"]), {"core", "build", "infrastructure", "media"})
        for package in config["packages"]:
            self.assertTrue(set(package["profiles"]) <= set(config["profiles"]["Full"]))
        self.assertEqual(config["pnpm_version"], "10.20.0")
        self.assertIn("3.12", config["managed_python"])

    def test_github_description(self):
        description = (ROOT / "GITHUB_DESCRIPTION.txt").read_text().strip()
        self.assertLessEqual(len(description), 350)
        self.assertNotIn("\n", description)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def put(self, path, data=""):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data, encoding="utf-8")

    def test_locked_and_skips(self):
        self.put("one/pyproject.toml", '[project]\nname="one"\nversion="1"')
        self.put("one/uv.lock")
        self.put("two/package.json", '{"name":"two","packageManager":"pnpm@10.20.0"}')
        self.put("two/pnpm-lock.yaml")
        self.put("three/package.json", '{"name":"three"}')
        self.put("three/package-lock.json")
        self.put("rust/Cargo.toml")
        self.put("rust/Cargo.lock")
        for ignored in ("node_modules", ".venv", "docs", "backups"):
            self.put(f"one/{ignored}/package.json", '{"name":"ignored"}')
        jobs = kp.discover(self.root)
        self.assertEqual(len(jobs), 4)
        self.assertEqual({j.ecosystem for j in jobs}, {"python/uv", "javascript/pnpm", "javascript/npm", "rust/cargo"})
        self.assertTrue(all(j.status == "ready" for j in jobs))
        self.assertIn(["uv", "sync", "--locked"], [j.commands[0] for j in jobs])
        pnpm = next(j for j in jobs if j.ecosystem == "javascript/pnpm")
        self.assertEqual(pnpm.commands[0], ["npx", "--yes", "pnpm@10.20.0", "install", "--frozen-lockfile", "--ignore-scripts"])
        self.assertIn(["npm", "ci", "--ignore-scripts"], [j.commands[0] for j in jobs])

    def test_workspace_root_only(self):
        self.put("workspace/package.json", '{"workspaces":["packages/*"],"packageManager":"pnpm@10.20.0"}')
        self.put("workspace/pnpm-lock.yaml")
        self.put("workspace/packages/sub/package.json", '{"name":"child"}')
        self.put("py/pyproject.toml", '[project]\nname="parent"\nversion="1"\n[tool.uv.workspace]\nmembers=["libs/*"]')
        self.put("py/uv.lock")
        self.put("py/libs/child/pyproject.toml", '[project]\nname="child"\nversion="1"')
        self.assertEqual(len(kp.discover(self.root)), 2)

    def test_conflict_and_unlocked(self):
        self.put("conflict/package.json", '{"packageManager":"npm@10.0.0"}')
        self.put("conflict/pnpm-lock.yaml")
        self.put("legacy/requirements.txt", "jsonschema>=4.20\n")
        self.put("unlocked/pyproject.toml", '[project]\nname="abc"\nversion="1"')
        self.put("node/package.json", '{"name":"abc"}')
        self.put("poetry/pyproject.toml", '[tool.poetry]\nname="abc"')
        self.put("poetry/poetry.lock")
        self.assertTrue(all(j.status == "manual" for j in kp.discover(self.root)))
        jobs = kp.discover(self.root, allow_unlocked=True, allow_scripts=True)
        self.assertEqual(sum(j.status == "ready" for j in jobs), 3)
        node = next(j for j in jobs if Path(j.path).name == "node")
        self.assertEqual(node.commands, [["npm", "install"]])
        req = next(j for j in jobs if j.ecosystem == "python/requirements")
        self.assertIn("venv", req.commands[0])
        self.assertIn("check", req.commands[-1])

    def test_bad_metadata(self):
        self.put("bad/package.json", "[]")
        self.put("bad2/pyproject.toml", "[...")
        self.assertEqual([j.status for j in kp.discover(self.root)], ["manual", "manual"])

    def test_plan_no_subprocess(self):
        self.put("one/pyproject.toml", '[project]\nname="one"\nversion="1"')
        self.put("one/uv.lock")
        with patch.object(kp.subprocess, "run") as mocked:
            self.assertEqual(kp.main([str(self.root)]), 0)
            mocked.assert_not_called()
        self.assertFalse((self.root / "one/.venv").exists())

    def test_apply_and_return_codes(self):
        self.put("one/pyproject.toml", '[project]\nname="one"\nversion="1"')
        self.put("one/uv.lock")
        self.put("two/package.json", '{"name":"two"}')
        with patch.object(kp.shutil, "which", return_value="/fake/tool"), patch.object(kp.subprocess, "run", return_value=subprocess.CompletedProcess(["uv"], 0)):
            self.assertEqual(kp.main([str(self.root), "--apply"]), 2)
        with patch.object(kp.shutil, "which", return_value=None):
            self.assertEqual(kp.main([str(self.root), "--apply"]), 1)

    def test_json_report_no_overwrite(self):
        self.put("one/package.json", '{"name":"one"}')
        report = self.root / "new-plan.json"
        self.assertEqual(kp.main([str(self.root), "--report", str(report)]), 0)
        self.assertEqual(json.loads(report.read_text())["counts"]["manual"], 1)
        with self.assertRaises(SystemExit):
            kp.main([str(self.root), "--report", str(report)])


if __name__ == "__main__":
    unittest.main()
