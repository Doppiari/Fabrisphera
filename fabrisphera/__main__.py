# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fabrisphera CLI."""

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from .engine import Engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("~/.local/state/fabrisphera/engine.sqlite"))
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import")
    importer.add_argument("worktree")
    runner = commands.add_parser("run")
    runner.add_argument("project", type=int)
    runner.add_argument("action", choices=("verify-evidence", "verify-context", "agent-navigation"))
    runner.add_argument("--catalog", help="path inside the selected project for verify-context")
    for name in ("projects", "runs", "events", "recover", "gui"):
        commands.add_parser(name)
    args = parser.parse_args()
    try:
        engine = Engine(args.db)
        if args.command == "gui":
            from .gui import launch
            launch(engine)
            return 0
        if args.command == "import":
            result = {"project": engine.import_project(args.worktree)}
        elif args.command == "run":
            result = engine.execute(args.project, args.action, catalog=args.catalog)
        elif args.command == "recover":
            result = {"interrupted": engine.recover()}
        else:
            result = engine.list(args.command)
        print(json.dumps(result, indent=2))
        return int(args.command == "run" and result["status"] not in {"passed", "completed"})
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        print(f"fabrisphera: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
