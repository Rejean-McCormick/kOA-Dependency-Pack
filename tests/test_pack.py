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
        self.put("rust/Cargo.toml", '[package]\nname="demo"\nversion="0.1.0"')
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

    def test_exclude_named_backups_and_reference_folders(self):
        for name in ("active", "Khorus-backup-20261208", "_references", "archive-2025", "References"):
            self.put(f"{name}/package.json", "{}")
            self.put(f"{name}/package-lock.json")
        default = kp.discover(self.root)
        self.assertEqual([Path(j.path).name for j in default], ["active"])
        explicit = kp.discover(self.root, include_references=True)
        self.assertEqual({Path(j.path).name for j in explicit}, {"active", "_references", "References"})

    def test_cargo_explicit_workspace_members_exclude_independent(self):
        self.put("repo/Cargo.toml", '[workspace]\nmembers=["crates/*"]\nexclude=["crates/independent"]')
        self.put("repo/Cargo.lock")
        for name in ("a", "b", "independent"):
            self.put(f"repo/crates/{name}/Cargo.toml", f'[package]\nname="{name}"\nversion="0.1.0"')
        self.put("repo/crates/independent/Cargo.lock")
        jobs = kp.discover(self.root)
        self.assertEqual({Path(j.path).name for j in jobs}, {"repo", "independent"})
        self.assertTrue(all(j.status == "ready" for j in jobs))

    def test_invalid_cargo_member_is_one_manual_workspace(self):
        self.put("repo/Cargo.toml", '[workspace]\nmembers=["crates/*"]')
        self.put("repo/Cargo.lock")
        self.put("repo/crates/invalid/Cargo.toml", '//! source pasted into manifest')
        jobs = kp.discover(self.root)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].status, "manual")
        self.assertIn("Invalid member manifest", jobs[0].reason)

    def test_platform_policy_inherited_and_npm_os(self):
        self.put("linux/.koa-dependency-pack.json", '{"platform":"linux"}')
        self.put("linux/child/pyproject.toml", '[project]\nname="app"')
        self.put("linux/child/uv.lock")
        self.put("npm/package.json", '{"os":["!win32"]}')
        self.put("npm/package-lock.json")
        self.put("windows/package.json", '{"os":["win32"]}')
        self.put("windows/package-lock.json")
        win = {Path(j.path).name:j for j in kp.discover(self.root, host="windows")}
        self.assertEqual(win["child"].status, "manual")
        self.assertEqual(win["child"].commands, [])
        self.assertEqual(win["npm"].status, "manual")
        self.assertEqual(win["windows"].status, "ready")
        linux = {Path(j.path).name:j for j in kp.discover(self.root, host="linux")}
        self.assertEqual(linux["child"].status, "ready")
        self.assertEqual(linux["npm"].status, "ready")
        self.assertEqual(linux["windows"].status, "manual")

    def test_invalid_platform_fails_closed(self):
        self.put("one/.koa-dependency-pack.json", '{"platform":"unknown"}')
        self.put("one/package.json", "{}")
        self.put("one/package-lock.json")
        job = kp.discover(self.root)[0]
        self.assertEqual(job.status, "manual")
        self.assertEqual(job.commands, [])

    def test_selected_jobs_only_and_report(self):
        for name in ("a", "b"):
            self.put(f"{name}/pyproject.toml", '[project]\nname="app"')
            self.put(f"{name}/uv.lock")
        selected = kp.discover(self.root)[0]
        selection = self.root / "selection.json"
        selection.write_text(json.dumps({"schema_version":1,"root":str(self.root.resolve()),"ids":[selected.id]}))
        report = self.root / "result.json"
        with patch.object(kp.shutil, "which", return_value="/fake/tool"), patch.object(kp.subprocess, "run", return_value=subprocess.CompletedProcess(["uv"], 0)) as mocked:
            self.assertEqual(kp.main([str(self.root),"--apply","--selection",str(selection),"--report",str(report)]),0)
            self.assertEqual(mocked.call_count, 1)
            self.assertEqual(mocked.call_args.kwargs["cwd"], selected.path)
        self.assertEqual(json.loads(report.read_text())["counts"]["completed"], 1)

    def test_retry_v1_replans_failed_only_and_ignores_saved_commands(self):
        for name in ("a", "b", "_references"):
            self.put(f"{name}/package.json", "{}")
            self.put(f"{name}/package-lock.json")
        prior = self.root / "old.json"
        rows = [{"path":str(self.root/name),"ecosystem":"javascript/npm","status":status,"commands":[["UNTRUSTED"]]}
                for name,status in (("a","failed"),("b","completed"),("_references","failed"))]
        prior.write_text(json.dumps({"schema_version":1,"root":str(self.root.resolve()),"mode":"apply","jobs":rows}))
        report = self.root / "retry.json"
        with patch.object(kp.shutil, "which", return_value="/fake/npm"), patch.object(kp.subprocess, "run", return_value=subprocess.CompletedProcess(["npm"], 0)) as mocked:
            self.assertEqual(kp.main([str(self.root),"--apply","--retry-report",str(prior),"--report",str(report)]),2)
            self.assertEqual(mocked.call_count,1)
            self.assertEqual(mocked.call_args.args[0][1:],["ci","--ignore-scripts"])
        current = json.loads(report.read_text())
        self.assertEqual(current["counts"]["completed"],1)
        self.assertEqual(len(current["unmatched_ids"]),1)

    def test_retry_rejects_outside_root(self):
        prior = self.root / "old.json"
        prior.write_text(json.dumps({"schema_version":1,"root":str(self.root.resolve()),"mode":"apply","jobs":[
            {"path":str(self.root.parent),"ecosystem":"javascript/npm","status":"failed"}]}))
        with self.assertRaises(ValueError):
            kp.failed_ids(self.root.resolve(),prior)

    def test_structured_audit_is_reporting_only(self):
        self.put("app/package.json", '{"packageManager":"pnpm@10.20.0"}')
        self.put("app/pnpm-lock.yaml")
        job = kp.discover(self.root)[0]
        job.status = "completed"
        response = subprocess.CompletedProcess(["pnpm"],1,stdout=json.dumps({"metadata":{"vulnerabilities":{"high":2,"critical":1}}}))
        with patch.object(kp.shutil, "which", return_value="/fake/npx"), patch.object(kp.subprocess, "run", return_value=response) as mocked:
            kp.audit_job(job)
            self.assertEqual(mocked.call_args.args[0],["/fake/npx","--yes","pnpm@10.20.0","audit","--json"])
        self.assertEqual(job.audit["status"],"findings")
        self.assertEqual(job.audit["counts"]["critical"],1)
        self.assertEqual(job.status,"completed")

    def test_audit_invalid_response_is_not_clear(self):
        job = kp.Job(str(self.root), "javascript/npm", "completed", "test", [["npm","ci"]])
        response = subprocess.CompletedProcess(["npm"],1,stdout='{"metadata":{"vulnerabilities":{}}}')
        with patch.object(kp.shutil, "which", return_value="/fake/npm"), patch.object(kp.subprocess, "run", return_value=response):
            kp.audit_job(job)
        self.assertEqual(job.audit["status"],"unavailable")

    def test_uv_explicit_platform_environments(self):
        self.put("one/pyproject.toml", """[project]
name="one"
[tool.uv]
environments=["sys_platform == 'linux'"]""")
        self.put("one/uv.lock")
        self.assertEqual(kp.discover(self.root, host="windows")[0].status, "manual")
        self.assertEqual(kp.discover(self.root, host="linux")[0].status, "ready")

    def test_cargo_workspace_explicit_member_pointer(self):
        self.put("repo/Cargo.toml", "[workspace]")
        self.put("repo/Cargo.lock")
        self.put("repo/crates/one/Cargo.toml", '[package]\nname="one"\nworkspace="../.."')
        jobs = kp.discover(self.root)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].status, "ready")


if __name__ == "__main__":
    unittest.main()
