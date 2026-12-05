# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exercise the actual local runner using project fixtures."""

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
