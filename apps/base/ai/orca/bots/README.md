# Software factory bots

The three `SOUL.md` files here are the canonical, version-controlled Planner, Coder and Reviewer definitions. They were derived from the existing live definitions. The Orca server is defined in `../release/helmrelease.yaml`; its home is persisted on the `orca-home` PVC. Flux does not automatically install these definitions. Changes here need review and an intentional sync in the target Orca environment.

Orca owns the other contents of each bot home: `bot.json`, `AGENTS.md`, `CLAUDE.md`, `MEMORY.md`, `memory/`, and any runtime state, credentials or other generated files. Keep those dynamic files unversioned and do not copy entire bot directories. Review any local `SOUL.md` edits before replacing them; merge wanted changes into this canonical source first.

## Drift check and sync

Run from a trusted checkout in the environment whose bot homes are being managed. The default target is `~/.orca/bots`; `--home` selects a different bots directory. The check prints a unified diff from live to canonical, exits 1 on drift and never writes. Review the output and target carefully. After approval, explicitly apply the same reviewed revision, then check again:

```sh
python3 apps/base/ai/orca/bots/sync.py --home "$HOME/.orca/bots"
python3 apps/base/ai/orca/bots/sync.py --home "$HOME/.orca/bots" --apply
python3 apps/base/ai/orca/bots/sync.py --home "$HOME/.orca/bots"
```

Apply replaces only the three `SOUL.md` files, creating missing bot directories if needed; it does not delete other files. It refuses symlinked bot directories or definition files. Back up any live definitions you need before applying. The script is manual and does not restart Orca; confirm how the running server reloads bot definitions before relying on a change.

Run the isolated workflow validation with `python3 -m unittest discover -s apps/base/ai/orca/bots -p 'test_*.py'`.
