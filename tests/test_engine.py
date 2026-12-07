# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the actual local runner using project fixtures."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fabrisphera.engine import Engine


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "work"
        self.root.mkdir()
        (self.root / "scripts").mkdir()
        self.script = self.root / "scripts/verify_repo.py"
        self.script.write_text("print('checked')\n")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.path = base / "state" / "test.sqlite"
        self.engine = Engine(self.path)
        self.project = self.engine.import_project(self.root)

    def test_exit_and_evidence_survive_reopening(self):
        self.assertEqual(self.engine.execute(self.project, "verify-evidence")["status"], "passed")
        self.script.write_text("raise SystemExit(4)\n")
        self.assertEqual(self.engine.execute(self.project, "verify-evidence")["exit_code"], 4)
        second = Engine(self.path)
        self.assertEqual([run["status"] for run in second.list("runs")], ["failed", "passed"])
        self.assertIn("checked", [event["detail"].strip() for event in second.list("events")])

    def test_runs_context_verification_and_records_a_failed_catalog(self):
        (self.root / "README.md").write_text("[Develop](DEVELOPMENT.md)\n")
        (self.root / "DEVELOPMENT.md").write_text("# Development\n")
        catalog = self.root / "workspace.json"
        data = {
            "version": 1,
            "name": "Fixture",
            "repositories": {"project": {"checkout": ".", "entry": "DEVELOPMENT.md", "docs": []}},
            "interfaces": [],
            "routes": {"release": {
                "summary": "Check release context", "inputs": ["project:DEVELOPMENT.md"],
                "sources": ["project:README.md"], "contracts": [], "checks": ["project:README.md"],
                "gates": [], "evidence": [],
            }},
        }
        catalog.write_text(json.dumps(data))
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        self.assertEqual(self.engine.execute(self.project, "verify-context")["status"], "passed")
        data["routes"]["release"]["sources"] = ["project:missing.md"]
        catalog.write_text(json.dumps(data))
        result = self.engine.execute(self.project, "verify-context")
        self.assertEqual((result["status"], result["exit_code"]), ("failed", 1))
        with self.assertRaisesRegex(ValueError, "unsafe"):
            self.engine.execute(self.project, "verify-context", catalog="../workspace.json")
        evidence = [event["detail"] for event in self.engine.list("events") if event["kind"] == "test output"]
        self.assertIn("project:missing.md", evidence[0])
        self.assertIn("Context valid for project", evidence[1])

    def test_no_conflicting_task_and_recovery(self):
        with self.engine.database() as db:
            db.execute("INSERT INTO runs (project,action,status,controller,started) VALUES (?, ?, ?, ?, ?)",
                       (self.project, "verify-evidence", "running", 100, 0))
        with (
            patch("fabrisphera.engine.process_exists", return_value=True),
            self.assertRaisesRegex(ValueError, "already running"),
        ):
            self.engine.execute(self.project, "verify-evidence")
        with patch("fabrisphera.engine.process_exists", return_value=False):
            self.assertEqual(self.engine.recover(), 1)
        self.assertEqual(self.engine.list("runs")[0]["status"], "interrupted")

    def test_timeout_and_symlink_refusal(self):
        self.script.write_text("from time import sleep\nsleep(5)\n")
        self.assertEqual(self.engine.execute(self.project, "verify-evidence", timeout=.1)["status"], "timed-out")
        original = self.script.rename(self.script.with_suffix(".source.py"))
        self.script.symlink_to(original)
        with self.assertRaisesRegex(ValueError, "regular"):
            self.engine.execute(self.project, "verify-evidence")
