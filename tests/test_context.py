# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only context CLI, bounded paths and fresh-reader navigation tests."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]



def run(*args, expected=0, input_data=None):
    outcome = subprocess.run([sys.executable, "-B", "-m", "fabrisphera.context", *map(str, args)],
                             cwd=ROOT, input=input_data, text=True, capture_output=True, check=False)
    if outcome.returncode != expected:
        raise AssertionError(f"expected exit {expected}, got {outcome.returncode}: {outcome.stderr}")
    return outcome


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        git(root, "init")
        git(root, "config", "user.email", "fixture@example.invalid")
        git(root, "config", "user.name", "Fixture")
        (root / "docs/engineering").mkdir(parents=True)
        for path in ("README.md", "DEVELOPMENT.md", "docs/engineering/README.md", "docs/engineering/audit.md"):
            (root / path).write_text("[Development](DEVELOPMENT.md)\n" if path == "README.md" else "# Demo\n")
        design = root / "docs/engineering/context.json"
        design.write_text(json.dumps({"version": 1, "name": "Fixture",
            "repositories": {"platform": {"checkout": ".", "entry": "DEVELOPMENT.md",
                                          "docs": ["docs/engineering/README.md", "docs/engineering/audit.md"]}},
            "routes": {"release": {
            "summary": 'Route </script><script>unexpected()</script>',
            "inputs": ["platform:DEVELOPMENT.md"],
            "sources": ["platform:README.md"],
            "contracts": [],
            "checks": ["platform:README.md"],
            "gates": [],
            "evidence": [],
        }}, "interfaces": []}))
        git(root, "add", ".")
        git(root, "commit", "-m", "Development fixture")
        yield root, ("--catalog", str(design), "--base", str(root))


class EngineeringContext(unittest.TestCase):
    def test_walk_from_clean_process(self):
        with fixture() as (root, args):
            task = json.loads(run(*args, "route", "release").stdout)
            self.assertEqual(task["checks"], ["platform:README.md"])
            current = json.loads(run(*args, "state").stdout)
            self.assertIn("qualification", current)
            self.assertNotIn("passed", current)
            playbooks = root / "playbooks"
            playbooks.mkdir()
            for name, body in {"base": "---\n", "lab": "- import_playbook: base.yml\n",
                               "host": "- import_playbook: lab.yml\n"}.items():
                (playbooks / f"{name}.yml").write_text(body)
            git(root, "add", "playbooks")
            result = json.loads(run(*args, "impact", "platform:playbooks/base.yml").stdout)
            self.assertEqual(result["consumers"], ["platform:playbooks/host.yml", "platform:playbooks/lab.yml"])

    def test_handoff_matches_and_refuses_changed_index(self):
        # F. Different dirty contents at the same HEAD and dirty flag must not match.
        with fixture() as (root, args):
            readme = root / "README.md"
            readme.write_text("# First revision\n")
            captured = run(*args, "snapshot").stdout
            run(*args, "resume", input_data=captured)
            readme.write_text("# Second revision\n")
            self.assertIn("stale", run(*args, "resume", expected=1, input_data=captured).stderr)
            readme.write_text("# First revision\n")
            git(root, "add", "README.md")
            self.assertIn("stale", run(*args, "resume", expected=1, input_data=captured).stderr)
            (root / "draft.txt").write_text("untracked fixture")
            outcome = run(*args, "snapshot", expected=1)
            self.assertNotIn("draft.txt", outcome.stderr)

    def test_components_in_one_worktree_keep_separate_state_and_paths(self):
        with fixture() as (root, args):
            bootstrap = root / "bootstrap"
            bootstrap.mkdir()
            entry = bootstrap / "DEVELOPMENT.md"
            entry.write_text("[Platform development](../DEVELOPMENT.md)\n")
            (bootstrap / "README.md").write_text("[Development](DEVELOPMENT.md)\n")
            (root / "DEVELOPMENT.md").write_text("[Bootstrap](bootstrap/DEVELOPMENT.md)\n")
            catalog = Path(args[1])
            data = json.loads(catalog.read_text())
            data["repositories"]["bootstrap"] = {
                "checkout": "bootstrap", "entry": "DEVELOPMENT.md", "docs": [],
            }
            data["routes"]["release"]["sources"].append("bootstrap:DEVELOPMENT.md")
            catalog.write_text(json.dumps(data))
            git(root, "add", ".")
            git(root, "commit", "-m", "Add bootstrap component")
            run(*args, "check", "--all-entries")
            run(*args, "--only", "bootstrap", "check")
            index = json.loads(run(*args, "map").stdout)
            references = {node["id"] for node in index["nodes"]}
            self.assertIn("bootstrap:DEVELOPMENT.md", references)
            self.assertNotIn("platform:bootstrap/DEVELOPMENT.md", references)
            self.assertNotIn("bootstrap:docs/engineering/audit.md", references)
            first = json.loads(run(*args, "snapshot").stdout)["repositories"]
            entry.write_text("# Revised bootstrap\n")
            second = json.loads(run(*args, "snapshot").stdout)["repositories"]
            self.assertEqual(second["platform"], first["platform"])
            self.assertNotEqual(second["bootstrap"], first["bootstrap"])
            self.assertEqual(second["bootstrap"]["head"], second["platform"]["head"])
            self.assertTrue(second["bootstrap"]["dirty"])
            self.assertFalse(second["platform"]["dirty"])
            (bootstrap / "scratch.txt").write_text("untracked draft")
            run(*args, "--only", "bootstrap", "snapshot", expected=1)
            run(*args, "--only", "platform", "snapshot")

    def test_reference_refuses_escapes_missing_files_and_symlinks(self):
        # J. Test both a false Markdown link and references to existing outside files.
        with fixture() as (root, args):
            docs = root / "docs/engineering/README.md"
            for target in ("missing.md", "%2e%2e/%2e%2e/%2e%2e", "/etc/passwd", "file:///etc/passwd"):
                with self.subTest(target=target):
                    docs.write_text(f"[Invalid]({target})\n")
                    self.assertIn("context:", run(*args, "check", expected=1).stderr)
            docs.write_text("````md\n```\n[Ignored](missing)\n````\n")
            run(*args, "check")
            (root / "DEVELOPMENT.md").unlink()
            (root / "DEVELOPMENT.md").symlink_to(root / "README.md")
            self.assertIn("symlink", run(*args, "check", expected=1).stderr)

    def test_malformed_contract_refuses_unknown_and_duplicate_metadata(self):
        with fixture() as (root, args):
            path = root / "docs/engineering/context.json"
            original = path.read_text()
            path.write_text('{"version": 1, "version": 2}')
            self.assertIn("duplicate JSON", run(*args, "check", expected=1).stderr)
            data = json.loads(original)
            data["routes"]["release"]["sources"] = [{"wrong": "type"}]
            path.write_text(json.dumps(data))
            self.assertIn("expected REPO:path", run(*args, "check", expected=1).stderr)
            data["routes"]["release"]["sources"] = ["foreign:README.md"]
            path.write_text(json.dumps(data))
            self.assertIn("unknown repository", run(*args, "check", expected=1).stderr)

    def test_reproducibility_and_safe_offline_html(self):
        with fixture() as (root, args):
            generated = run(*args, "map").stdout
            self.assertEqual(generated, run(*args, "map").stdout)
            result = root / "snapshot.json"
            # Ignore the export so the repository dirty flag stays identical.
            with (root / ".git/info/exclude").open("a") as ignore:
                ignore.write("\n/snapshot.json\n")
            result.write_text(generated)
            run(*args, "check", "--against", result)
            result.write_text("{}\n")
            self.assertIn("map is stale", run(*args, "check", "--against", result, expected=1).stderr)
            html = run(*args, "html", "--from-dir", root).stdout
            self.assertIn('"href": "./DEVELOPMENT.md"', html)
            self.assertNotIn("</script><script>unexpected()", html)
            self.assertNotIn("script src=", html)

    def test_platform_contract(self):
        run("check", "--all-entries")


if __name__ == "__main__":
    unittest.main()
