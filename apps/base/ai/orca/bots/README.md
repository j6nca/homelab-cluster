# Software factory bots

The versioned Coordinator and independent Reviewer definitions are delivered by Flux alongside the [workflow](WORKFLOW.md), [worker profile](worker-profiles/implementation.md), and [templates](templates/). These describe the workflow; they do not provision workers or enforce permissions.

| Source under `bots/` | Runtime path |
| --- | --- |
| `coordinator/SOUL.md` | `/home/node/.orca/bots/planner/SOUL.md` (the bot displayed as Coordinator) |
| `reviewer/SOUL.md` | `/home/node/.orca/bots/reviewer/SOUL.md` |
| `WORKFLOW.md` | `/etc/orca/software-factory/WORKFLOW.md` |
| `worker-profiles/implementation.md` | `/etc/orca/software-factory/worker-profiles/implementation.md` |
| `templates/*.md` | `/etc/orca/software-factory/templates/*.md` |

Kustomize generates content-hashed ConfigMaps. Only the two SOUL files are mounted into the durable `orca-home` PVC, as read-only file mounts; other bot files and directories remain Orca-owned. An init container creates missing parent directories and empty mount points, rejecting symlinks; it never copies definitions into the PVC. Existing SOUL files are hidden, not overwritten. The software-factory directory is a separate read-only ConfigMap mount. New profiles or templates must also be added to the generator and volume item mappings.

A definition change changes the generated ConfigMap name and HelmRelease pod template, causing a rollout. File `subPath` mounts do not receive live ConfigMap updates; the rollout is required. Orca's in-process reload behavior is not assumed: verify the new pod and bot behavior after reconciliation, and start a new session if an existing session retains previous instructions.

## Migration and rollback

Stop new dispatches and finish or hand off active work before rollout. Securely back up the live Planner and Reviewer SOUL files and review local changes before they become hidden; incorporate desired changes into Git. Coordinator uses the existing `planner` home, not a new `coordinator` home. This change does not rename bots, provision a Reviewer, migrate identity or state, or retire legacy bots. Confirm the displayed identities, permissions, worker dispatch and independent review behavior before routing work to them. Preserve `bot.json`, memory, chats, credentials and all other Orca-owned files.

After Flux reconciliation, check `kubectl -n orca rollout status deployment/orca-app`, inspect the mounted files without printing private state, and confirm the workflow is readable. If startup fails on a symlink or unsuitable mount point, inspect the PVC safely and resolve it without removing unrelated data. To roll back, revert the Git change and let Flux reconcile: the prior PVC SOUL files become visible again (a newly created mount point may be empty). Restore a reviewed backup if needed, and restart sessions; do not manually copy definitions into the PVC as a production sync path.
