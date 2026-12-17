# Software factory bots

The Coordinator and independent Reviewer `SOUL.md` files are the canonical durable bot definitions. The versioned [implementation worker profile](worker-profiles/implementation.md) defines stable authority for ephemeral workers; task-specific plans, assignments and reports use the separate [templates](templates/). See [WORKFLOW.md](WORKFLOW.md) for dispatch, review and human merge authority. These files describe the workflow; they do not provision workers or enforce permissions.

Orca's home is persisted on the `orca-home` PVC. Flux does not install these definitions automatically. Orca owns `bot.json`, `AGENTS.md`, `CLAUDE.md`, `MEMORY.md`, `memory/`, runtime state, credentials and other generated files in each home. Keep these unversioned and do not copy entire bot directories. Review local `SOUL.md` edits and merge wanted changes into the canonical source before replacing them.

## Drift check and sync

Run from a trusted checkout in the target environment. The default bots directory is `~/.orca/bots`; `--home` selects another. The default check prints a unified diff from live to canonical, exits 1 on drift and never writes. Review the output and target, then explicitly apply the same reviewed revision and check again:

```sh
python3 apps/base/ai/orca/bots/sync.py --home "$HOME/.orca/bots"
python3 apps/base/ai/orca/bots/sync.py --home "$HOME/.orca/bots" --apply
python3 apps/base/ai/orca/bots/sync.py --home "$HOME/.orca/bots"
```

Apply replaces only Coordinator and Reviewer `SOUL.md` files, creating missing bot directories if needed; it does not delete other files. It refuses symlinked bot directories or definition files. Back up live definitions as needed. Sync is manual and does not restart Orca; confirm how the running server reloads definitions before relying on a change.

## Migration from Planner and Coder

1. Stop dispatching new work to the legacy Planner and Coder, and finish or explicitly hand off their active work. Inventory their live definitions and state, and securely back up anything needed; review local edits and incorporate desired behavior into the new canonical files through normal review.
2. Review the Coordinator, Reviewer and worker profile, and confirm that the target environment can dispatch isolated ephemeral workers with the intended permissions. Check drift, explicitly apply the reviewed revision and check again using the commands above. Verify the two durable bots and how Orca reloads them before routing work to the new workflow.
3. Disable or retire the legacy bots through the appropriate Orca administration procedure only after confirming the handoff and backups. Preserve their live homes until the owner separately decides how to handle them. This sync never reads, modifies or deletes Planner or Coder homes.

Run isolated validation with `python3 -m unittest discover -s apps/base/ai/orca/bots -p 'test_*.py'`.
