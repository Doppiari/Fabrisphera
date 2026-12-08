# Fabrisphera by Doppiari

**Forge of possibilities.** Autonomous Product Engineering Platform.

Fabrisphera is a local engineering environment for importing Git worktrees,
navigating architecture and recording actual task execution and evidence.
Custosphera is its first integration and remains independently usable.

Start with [DEVELOPMENT.md](DEVELOPMENT.md) for development and [architecture](docs/architecture.md)
for the current capability and safety boundaries.

## Run locally

Use Linux with Python 3.10+, Git and Tk for the desktop. The Custosphera
evidence task also requires PyYAML in the selected Python environment.
Agent navigation is optional and requires a separately authenticated Codex CLI.

```bash
python3 -B -m fabrisphera gui
python3 -B -m fabrisphera import /path/to/Custosphera
python3 -B -m fabrisphera projects
python3 -B -m fabrisphera run 1 verify-context --catalog docs/engineering/context.json
python3 -B -m fabrisphera events
```

Select the project ID shown by `import`. In the GUI, import a Git worktree,
select it and use **Verify evidence** for the Custosphera evidence checkout.
Use **Verify architecture** to select a local context catalog and record
the validator's actual result in the event stream.
**Agent navigation** sends a fixed read-only orientation prompt through Codex.
Review any imported checkout before approving code execution. The software
runs the local verifier as the current user and stores execution output in a
private local database. Use `--db PATH` before the command to select another
database for development.

```bash
python3 -B -m fabrisphera.context route
python3 -B -m fabrisphera.context check --all-entries
python3 -B -m unittest discover -s tests
```

For Custosphera pass its context JSON as `--catalog` and the canonical
worktree as `--base`, before `route`, `impact` or `html`. A catalog for
separate worktrees uses their common parent. Redirect the
HTML output to a file outside the source tree. Add `html --from-dir DIRECTORY`
to enable local source links.

Original eligible software is [AGPL-3.0-or-later](LICENSING.md). Third-party
notices are preserved. User projects keep their own licences. Professional
support and managed services are described in the [commercial strategy](docs/commercial.md).
