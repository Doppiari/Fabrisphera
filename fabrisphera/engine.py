# SPDX-License-Identifier: AGPL-3.0-or-later
"""Local task records and execution shared by the GUI and CLI."""

import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .context import safe_file

# Explicit actions only. Imported files and provider responses cannot add commands.
EVIDENCE_CHECK = "scripts/verify_repo.py"
CONTEXT_RUNNER = """
import sys
sys.path.insert(0, sys.argv.pop(1))
from fabrisphera.context import main
raise SystemExit(main())
"""
AGENT_PROMPT = (
    "Run a read-only engineering navigation check. Read README.md and DEVELOPMENT.md if present. "
    "Report the purpose of this repository, what owns release evidence, and which local test "
    "validates the evidence. Use local files only. Do not edit, install, or read credentials."
)


class Engine:
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        if self.path.stat().st_mode & 0o077:
            raise ValueError("The engine database must be private to the current user")
        with self.database() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY, root TEXT UNIQUE NOT NULL, name TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY, project INTEGER NOT NULL REFERENCES projects(id),
                    action TEXT NOT NULL, status TEXT NOT NULL, controller INTEGER NOT NULL,
                    worker INTEGER, started REAL NOT NULL, ended REAL, exit_code INTEGER
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_active_run
                ON runs(project) WHERE status = 'running';
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, run INTEGER NOT NULL REFERENCES runs(id),
                    kind TEXT NOT NULL, detail TEXT NOT NULL
                );
            """)

    @contextmanager
    def database(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def import_project(self, directory):
        root = Path(directory).expanduser().resolve(strict=True)
        top = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(root),
                              "rev-parse", "--show-toplevel"], text=True, capture_output=True, check=True)
        if Path(top.stdout.rstrip()).resolve() != root:
            raise ValueError("Select the root of a Git worktree")
        with self.database() as db:
            db.execute("INSERT OR IGNORE INTO projects (root, name) VALUES (?, ?)", (str(root), root.name))
            return db.execute("SELECT id FROM projects WHERE root = ?", (str(root),)).fetchone()["id"]

    def list(self, table):
        queries = {
            "projects": "SELECT * FROM projects ORDER BY id",
            "runs": "SELECT * FROM runs ORDER BY id DESC LIMIT 100",
            "events": "SELECT * FROM events ORDER BY id DESC LIMIT 200",
        }
        with self.database() as db:
            return [dict(row) for row in db.execute(queries[table])]

    def _record(self, run, kind, detail):
        with self.database() as db:
            db.execute("INSERT INTO events (run, kind, detail) VALUES (?, ?, ?)", (run, kind, detail))

    def recover(self):
        """Mark abandoned records interrupted only after both recorded processes have gone."""
        with self.database() as db:
            rows = db.execute("SELECT id, controller, worker FROM runs WHERE status = 'running'").fetchall()
            count = 0
            for row in rows:
                if any(pid and process_exists(pid) for pid in (row["controller"], row["worker"])):
                    continue
                updated = db.execute("UPDATE runs SET status='interrupted', ended=? WHERE id=? AND status='running'",
                                     (time.time(), row["id"]))
                if updated.rowcount:
                    db.execute("INSERT INTO events (run, kind, detail) VALUES (?, 'interrupted', ?)",
                               (row["id"], "Controller and worker no longer present"))
                    count += 1
            return count

    def execute(self, project, action, timeout=90, *, catalog=None):
        if catalog is not None and action != "verify-context":
            raise ValueError("A catalog is only used for the context check")
        self.recover()
        with self.database() as db:
            row = db.execute("SELECT root FROM projects WHERE id=?", (project,)).fetchone()
            if row is None:
                raise ValueError("Unknown project")
            root = Path(row["root"])
            if action == "verify-evidence":
                script = root / EVIDENCE_CHECK
                if not script.is_file() or script.resolve() != script:
                    raise ValueError("This action requires a regular scripts/verify_repo.py in the imported tree")
                command = [sys.executable, "-B", EVIDENCE_CHECK]
            elif action == "verify-context":
                source = safe_file(root, catalog if catalog is not None else "workspace.json")
                package = Path(__file__).resolve().parents[1]
                command = [sys.executable, "-I", "-B", "-c", CONTEXT_RUNNER, str(package),
                           "--catalog", str(source), "--base", str(root), "check", "--all-entries"]
            elif action == "agent-navigation":
                command = ["codex", "exec", "--ephemeral", "--ignore-user-config",
                           "--sandbox", "read-only", "--json", AGENT_PROMPT]
            else:
                raise ValueError("Unknown action")
            try:
                run = db.execute("INSERT INTO runs (project, action, status, controller, started) "
                                 "VALUES (?, ?, 'running', ?, ?)",
                                 (project, action, os.getpid(), time.time())).lastrowid
            except sqlite3.IntegrityError as exc:
                raise ValueError("A task is already running in this worktree") from exc
        self._record(run, "started", action)
        status, code = "failed", None
        try:
            revision = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "rev-parse", "HEAD"],
                cwd=root, capture_output=True, text=True, check=False)
            self._record(run, "revision", revision.stdout.strip() if revision.returncode == 0 else "No HEAD")
            with tempfile.TemporaryFile() as output:
                with subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL,
                                      stdout=output, stderr=subprocess.STDOUT, start_new_session=True) as worker:
                    with self.database() as db:
                        db.execute("UPDATE runs SET worker=? WHERE id=?", (worker.pid, run))
                    self._record(run, "worker", "Local process started")
                    try:
                        code = worker.wait(timeout=timeout)
                        if code == 0:
                            status = "completed" if action == "agent-navigation" else "passed"
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(worker.pid, signal.SIGTERM)
                            worker.wait(timeout=3)
                        except ProcessLookupError:
                            pass
                        except subprocess.TimeoutExpired:
                            os.killpg(worker.pid, signal.SIGKILL)
                        code = worker.wait()
                        status = "timed-out"
                output.seek(0)
                data = output.read(65_537)
                text = data[:65_536].decode(errors="replace")
                if len(data) > 65_536:
                    text += "\n[Output truncated at 64 KiB]"
                self._record(run, "agent output" if action == "agent-navigation" else "test output", text)
        except OSError as exc:
            self._record(run, "error", str(exc))
        finally:
            with self.database() as db:
                db.execute("UPDATE runs SET status=?, ended=?, exit_code=? WHERE id=?",
                           (status, time.time(), code, run))
                db.execute("INSERT INTO events (run, kind, detail) VALUES (?, ?, ?)",
                           (run, status, f"Exit code {code}" if code is not None else "No exit code"))
        return {"run": run, "status": status, "exit_code": code}


def process_exists(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
