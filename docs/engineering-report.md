# Engineering checkpoint

The former supervisor's installed Python process, configuration, local state
and history remain at the operator's installation. The existing active
workflow and old branch rules remain usable while functional migration is
tested. Keep real logs, credentials, private providers' local state and
machine-specific paths outside product history.

| Recovered area | Classification and disposition |
| --- | --- |
| Python scheduling, structured agent invocations, retry/quota state, independent reviewer and summaries | Generic patterns. The new engine implements the local execution/evidence slice and a read-only Codex adapter. General scheduling and adaptive review remain with the existing service until a compatible migration is tested. |
| Git worktree creation, base commit and release gate tracking | Shared protocol. The new engine imports explicit worktrees and records receipts. No shipping or state-changing hook is ported into the initial repository. |
| Bootstrap, nested lab runner, VM console, host apply and allowlisted privileged operations | Custosphera-specific. Operationally live and kept in the current controller. |
| Study notes, task queues, lap handoffs, archived decisions, local service telemetry | Execution history. Kept in their existing repositories and local stores. No raw content was copied into Fabrisphera. |
| Prior wrappers, controller backups, worker scripts and chat-bridge experiments | Historical or experimental. Retained in place. Reviewed migration must establish authorship and filter secrets before copying any legacy code. |
| New ICM navigation, reviewed interface map, revision snapshots and offline viewer | Generic native engine. The Custosphera checkout keeps its catalog, bounded handover guidance and audit. |

## Development sequence

1. Preserve and validate the first standalone CLI/GUI and context engine.
2. Add versioned provider sessions and import a sanitized copy of existing queued state with
   enough lineage to resume a historical task. Replay in a disposable worktree and compare
   scheduling, pause, recovery and guard semantics before moving a live task.
3. Add workflow DAGs, independent review, resource budgets and context-aware project import.
4. Add a Project Builder with explicit requirements, decisions and approval barriers.
5. Add authenticated worker capabilities, then guest and remote execution. Ship only after
   privilege separation, cancellation and credential-boundary tests pass.
6. Qualify reproducible desktop distribution and self-hosted engineering.
   Include the owner-approved mechanical sphere, accessible shared design
   tokens, verified real-event UI captures and application/release artwork.
   The native application uses its bundled exports from Doppiari's brand
   manifest. The architecture and execution views stay backed by local evidence.

## Licensing and publication boundary

The shipped tree contains new implementation, policy text and the explicitly
MIT-licensed ICM adaptations in [third-party](../third-party/README.md).
The [licensing policy](../LICENSING.md) separates AGPL coverage from user projects.
The legacy scheduler has multiple generations and no standalone licence in
its installation directory. Git author names and local paths do not establish
relicensing rights. Review specific source files and their provenance before
transferring legacy code into public history.

## Initial acceptance

- Nine automated tests cover the router, map, unsafe references, stale handoff,
  task evidence, timeout, conflict refusal and interruption recovery.
- The full Custosphera case loaded three worktrees and validated 11 routes and
  72 mapped edges. The adjacent Custosphera engineering audit records the
  fresh-reader and before/after benchmarks.
- A real local execution of the evidence repository's verifier exited 0.
  A second task ran Codex in read-only ephemeral mode and exited 0. Its
  navigation response was kept as an agent claim.
- An Xvfb desktop smoke test checked that the actual verifier result and the
  completion event for the Codex run appeared in the Tk interface.
- The installed supervisor was left in place. Its last observed state was
  waiting for a writer lane with the worktree and parked task preserved.
- Current limitations include no provider scheduling, no arbitrary command
  execution from catalogues, no Project Builder, no remote worker control,
  and no cutover of live legacy sessions.

## Custosphera consolidation

The context engine now supports both separate worktrees and declared components
of one product worktree. The Custosphera candidate passed validation for
15 task routes and 72 mapped relationships. The CLI and the branded Tk
desktop both ran **Verify architecture** against the actual candidate and
displayed its exit status from the private SQLite event database.
Eleven automated tests cover the updated engine and context.
