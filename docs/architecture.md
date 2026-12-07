# Local engineering architecture

## Current decision

Python preserves the existing engineering tooling and supports the first
vertical slice with few dependencies. SQLite stores project imports, runs and
events. Tk consumes the same local engine as the CLI. This validates the
boundary before selecting a multi-platform packaging and frontend stack.

The context module uses one versioned JSON catalog per ecosystem. Source and
release authorities remain in the imported repositories. The graph derives
inventory and literal Ansible relations from Git-indexed files. Reviewed
interfaces include their test pointers. Rendered HTML is offline. The context
engine performs no agent or validation execution.

Catalog checkout paths may identify a Git worktree root or a component
directory inside it. A declared component owns its subtree. The parent
component's inventory and dirty-state calculation exclude that subtree.
Components in the same worktree share a commit identity and have separate
index and working-tree hashes. Relative documentation links can cross the
declared component boundaries within that worktree.

The execution engine runs explicit local actions. A database constraint
prevents two live tasks in a single imported worktree under that database.
Results are based on process exit. Agent output is an engineering claim, so
the action uses completed rather than a passing validator verdict. Recovery
marks abandoned runs interrupted. PID-based recovery is conservative and
same-worktree coordination currently applies within a shared local database.
Low-level process crash windows, independent controllers and PID reuse need
a stronger worker lease before managed autonomous execution.

## Trust boundaries

Import reads Git identity. Approval of **Verify evidence** executes a known
entry point from the imported source as the local user. Approval of
**Agent navigation** uses an ephemeral, read-only Codex invocation with a
fixed prompt. Inspect the worktree and provider trust settings first.
The local database contains actual output and workspace paths. Keep it
private and exclude it from version control. Remote workers, publication,
unattended apply and privileged execution are outside this first milestone.

See [engineering report](engineering-report.md) for migration and test status.
