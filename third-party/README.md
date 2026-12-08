# Third-party notices

ICM Architect, Copyright (c) 2026 Jake Van Clief, MIT.
[Upstream commit](https://github.com/RinDig/icm-architect/tree/8bc2f5610d3843b3ffa31a142effe6b6337fef3c) · [MIT notice](ICM-MIT.txt)

| Original | Destination | Changes |
| --- | --- | --- |
| `scripts/links.py` | `fabrisphera/references.py` | Reused inline-link lexer pattern and adapted path scanning, with stricter repository containment at the caller. |
| `scripts/viz.py` | `fabrisphera/viewer.py` | Adapted reverse-link indexing and filters. Uses an offline DOM with typed JSON and no raw Markdown injection. |
| `SKILL.md`, `references/core.md`, `references/system-map.md`, `assets/templates/entry.md` | `DEVELOPMENT.md`, `workspace.json`, `docs/architecture.md` | Reused the progressive-loading method, source pointers, and walk concept. |

Python, SQLite, Tk and Git are system prerequisites and are not vendored.
Codex is an optional separately installed tool. Fabrisphera uses the
authenticated CLI instead of collecting or copying its credentials.
