# Upgrade Talos to v1.12.12 (remaining nodes)

| | |
|---|---|
| Status | planned, blocked on backups |
| From → to | v1.10.1 → v1.10.9 → v1.11.6 → v1.12.12 |
| Nodes | `k-worker-1` to `k-worker-5`, then `k-controlplane-1` |
| Expected impact | Apps restart as each worker drains. The Kubernetes API is down during each control plane reboot |

## Why

Brings every node to the version the AI worker runs. Kubernetes stays on
v1.33.0 and is upgraded separately.

## Before you start

- [ ] The [AI worker upgrade](upgrade-talos-v1.12.12-ai-worker.md) is done and stable
- [ ] Longhorn has a working backup target and a recent backup of every volume
- [ ] All Postgres databases are dumped (below) and one dump has been restored as a test
- [ ] The Postgres disruption budgets are off (below)

As of 2026-12-27 Longhorn has no available backup target, no Postgres backups
are configured, and the only Volsync source last synced on 2026-08-22.

Run every block in the same shell.

```bash
SCHEMATIC=613e1592b2da41ae5e265e8789429f22e121aab91cb4deb6bc3c0b6262961245
IMAGE=factory.talos.dev/metal-installer/$SCHEMATIC
BACKUP_DIR="$HOME/homelab-backups/$(date +%F)-talos-cluster"
(umask 077; mkdir -p "$BACKUP_DIR")
node_ip() { kubectl get node "$1" -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}'; }
CP_IP=$(node_ip k-controlplane-1)
```

Dump every database and take an etcd snapshot:

```bash
(umask 077
 kubectl get clusters.postgresql.cnpg.io -A -o json |
   jq -r '.items[] | "\(.metadata.namespace) \(.status.currentPrimary)"' |
   while read -r ns pod; do
     kubectl -n "$ns" exec "$pod" -c postgres -- pg_dumpall < /dev/null > "$BACKUP_DIR/$ns.sql"
   done
 talosctl -n "$CP_IP" etcd snapshot "$BACKUP_DIR/etcd-before.db")
grep -L 'PostgreSQL database cluster dump complete' "$BACKUP_DIR"/*.sql
```

Expect: no output from `grep`. Any file it lists is incomplete.

### Turn off the Postgres disruption budgets

Every database has one instance, and its budget blocks draining. In a PR, add
this to the `Cluster` in `components/postgres/cluster.yaml`:

```yaml
spec:
  enablePDB: false
```

After Flux applies it:

```bash
kubectl get pdb -A | grep postgres
```

Expect: no output. This also shows whether any database does not use the shared
component. `k-worker-5` runs one database, so it tests this before the nodes
that run several.

## Steps

### Order

| Order | Node | What restarts |
|---|---|---|
| 1 | `k-worker-1` | Lightest load |
| 2 | `k-worker-4` | Orca, qBittorrent |
| 3 | `k-worker-5` | Hermes, Paseo, `beacon` database |
| 4 | `k-worker-3` | Databases for getbud, media, open-webui, overwatch, paperless, synapse |
| 5 | `k-worker-2` | Databases for authentik, litellm, medium, waypoint. Home Assistant stays down because its Zigbee stick is here |
| 6 | `k-controlplane-1` | Kubernetes API |

Placement changes as nodes drain, so check each node before starting it:

```bash
kubectl get pods -A --field-selector "spec.nodeName=k-worker-1"
```

### 1. Drain a worker (Disruptive)

```bash
NODE=k-worker-1
NODE_IP=$(node_ip "$NODE")
kubectl drain "$NODE" --ignore-daemonsets --delete-emptydir-data --timeout=15m
```

Expect: `node/... drained`. If it times out, stop and find what is blocking it.

### 2. Upgrade one version at a time (Disruptive, three reboots)

Run once for each version, in order: `v1.10.9`, `v1.11.6`, `v1.12.12`.

```bash
VERSION=v1.10.9
talosctl -n "$NODE_IP" upgrade --drain=false --image "$IMAGE:$VERSION"
kubectl cordon "$NODE"
kubectl wait --for=condition=Ready "node/$NODE" --timeout=10m
talosctl -n "$NODE_IP" version --short
talosctl -n "$NODE_IP" get extensions
```

Expect: the server reports `$VERSION`, with `iscsi-tools` and
`util-linux-tools` listed.

### 3. Return the worker to service

```bash
kubectl uncordon "$NODE"
kubectl get pods -A --field-selector status.phase!=Running,status.phase!=Succeeded
kubectl get clusters.postgresql.cnpg.io -A
kubectl -n longhorn-system get volumes.longhorn.io -o json |
  jq -r '.items[] | select(.status.state == "attached" and .status.robustness != "healthy")
    | "\(.metadata.name) \(.status.robustness)"'
```

Before the next node: no stuck pods, every database healthy, and no output from
the last command. Then repeat from step 1.

### 4. Upgrade the control plane (Disruptive)

There is one control plane node, so the API is unavailable during each reboot.
Running workloads continue.

etcd is not pinned in the machine config, so v1.11 moves it from 3.5 to 3.6.
Take a snapshot before every version and copy it to a second machine.

```bash
VERSION=v1.10.9
talosctl -n "$CP_IP" etcd snapshot "$BACKUP_DIR/etcd-before-$VERSION.db"
talosctl -n "$CP_IP" upgrade --drain=false --image "$IMAGE:$VERSION"
talosctl -n "$CP_IP" etcd status
talosctl -n "$CP_IP" service etcd
kubectl wait --for=condition=Ready node/k-controlplane-1 --timeout=10m
kubectl get --raw='/readyz?verbose' | tail -n 3
```

Expect: etcd is healthy with no errors and `readyz check passed`. Repeat for
`v1.11.6` and `v1.12.12`.

### 5. Clean up

- Revert `enablePDB: false` and confirm the budgets return
- Record the v1.12.12 installer for these nodes under `talos/patches/`

## Verify

```bash
kubectl get nodes -o wide
flux get kustomizations -A --status-selector ready=false
```

Expect: every node is Ready on Talos v1.12.12, and nothing is listed as not
ready. Check sign-in through Authentik, Home Assistant and media apps by hand.

## Roll back

Workers (**Disruptive**), one version back:

```bash
talosctl -n "$NODE_IP" rollback
```

Control plane: rollback is only simple before v1.11. After etcd moves to 3.6,
going back may mean restoring the snapshot taken before that step. Read the
[Talos disaster recovery guide](https://docs.siderolabs.com/talos/v1.12/build-and-extend-talos/cluster-operations-and-maintenance/disaster-recovery)
before starting step 4.

## Log

| Date | Entry |
|---|---|
| 2026-12-27 | Planned. v1.10.9, v1.11.6 and v1.12.12 installers resolve for this schematic. No drain, upgrade, dump or restore has been run |
