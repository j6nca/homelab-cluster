# Maintenance

Runbooks for planned, hands-on work on the cluster: node upgrades, version
patches, migrations. Each file is the plan before the work and the log after
it. Nothing here is applied by Flux.

Routine changes that Flux rolls out from a merged PR do not need a runbook.
Write one when a person has to run commands, reboot a node or accept downtime.

## Naming

```
<action>-<target>-<version>[-<scope>].md
```

| Part | Values |
|---|---|
| `action` | `upgrade` (minor or major), `patch` (patch release), `configure` (same version, new settings), `migrate`, `replace`, `restore` |
| `target` | What changes: `talos`, `kubernetes`, `longhorn`, `cnpg`, ... |
| `version` | The version it ends on, such as `v1.12.12`. Use a date (`2026-12-27`) if there is no version |
| `scope` | Only if it covers part of the cluster: `ai-worker`, `controlplane` |

Examples: `upgrade-talos-v1.12.12-ai-worker.md`, `patch-kubernetes-v1.33.7.md`.

## Rules

1. Copy [TEMPLATE.md](TEMPLATE.md) and keep its sections in order.
2. Lead with commands. Every step has the exact command, then what a good
   result looks like. Keep explanation to what someone needs to decide.
3. Check commands before relying on them: use dry runs and read-only calls,
   and say in the runbook which steps have not been run.
4. Mark steps that reboot, drain or delete with **Disruptive**, and get
   approval before running them.
5. Do one node at a time. Say what must be healthy before the next one.
6. Give a rollback for each stage, including where rollback stops being simple.
7. While working, update the status and add dated log entries: what ran, what
   happened, and anything that differed from the plan. Correct the steps too.
8. Keep finished runbooks. For the next version, copy the file rather than
   rewriting history.

## Status

`planned` → `in progress` → `done`, or `rolled back` / `abandoned` with the
reason in the log.

## Keep out of these files

This repository is public. Never commit:

- Passwords, tokens, keys, certificates, `talosconfig` or `kubeconfig` content
- Machine configs, etcd snapshots or database dumps. An etcd snapshot contains
  every Kubernetes Secret
- Node IPs, public IPs, MAC addresses or serial numbers
- Raw command output that has not been read for any of the above

Use node names and look addresses up when running the command:

```bash
NODE=k-worker-1
NODE_IP=$(kubectl get node "$NODE" -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}')
```

Write backups outside the repository, in a directory only you can read.

## Index

| Runbook | Status |
|---|---|
| [Talos v1.12.12, AI worker](upgrade-talos-v1.12.12-ai-worker.md) | done |
| [Talos v1.12.12, AI worker GPU memory](configure-talos-v1.12.12-ai-worker-gpu-memory.md) | planned |
| [Talos v1.12.12, remaining nodes](upgrade-talos-v1.12.12-cluster.md) | planned |
