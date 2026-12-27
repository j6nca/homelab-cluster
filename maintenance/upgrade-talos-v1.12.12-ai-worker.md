# Upgrade Talos to v1.12.12 (AI worker)

| | |
|---|---|
| Status | planned |
| From → to | v1.10.1 → v1.10.9 → v1.11.6 → v1.12.12 |
| Nodes | `k-worker-ai-1` |
| Expected impact | Lemonade is down throughout. Longhorn volumes with a replica here run on one copy until they rebuild |

## Why

Loom v0.3.0, which runs Qwen4 in Lemonade, needs AMD KFD interface 1.18 or
later. Kernel 6.12 in Talos v1.10 provides 1.17, so `loom-serve` exits with
`gpu.device_create ... UNIMPLEMENTED`. Talos v1.12.12 ships kernel 6.18, which
provides 1.18.

Talos [only tests upgrades between adjacent minor versions](https://docs.siderolabs.com/talos/v1.12/configure-your-talos-cluster/lifecycle-management/upgrading-talos),
so go through the latest patch of each one. Kubernetes stays on v1.33.0.

## Before you start

Run every block in the same shell.

```bash
NODE=k-worker-ai-1
NODE_IP=$(kubectl get node "$NODE" -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}')
CP_IP=$(kubectl get node k-controlplane-1 -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}')
SCHEMATIC=3a33ec6dfc8cfd61d2a3db3caf97894f31e913952d71ce3c3fbbe565a3f08339
IMAGE=factory.talos.dev/metal-installer/$SCHEMATIC
BACKUP_DIR="$HOME/homelab-backups/$(date +%F)-talos-ai-worker"
(umask 077; mkdir -p "$BACKUP_DIR")
```

Check that the installers exist. The first request for a version can take a
minute while Image Factory builds it.

```bash
for v in v1.10.9 v1.11.6 v1.12.12; do
  curl -sL -o /dev/null -w "$v %{http_code}\n" \
    -H 'Accept: application/vnd.oci.image.index.v1+json' \
    "https://factory.talos.dev/v2/metal-installer/$SCHEMATIC/manifests/$v"
done
```

Expect: `200` for all three.

Check storage. This lists attached volumes that are not healthy:

```bash
kubectl -n longhorn-system get volumes.longhorn.io -o json |
  jq -r '.items[] | select(.status.state == "attached" and .status.robustness != "healthy")
    | "\(.metadata.name) \(.status.robustness)"'
```

Expect: no output. Do not continue otherwise.

Back up etcd and the `beacon` database, which has a replica on this node:

```bash
(umask 077
 talosctl -n "$CP_IP" etcd snapshot "$BACKUP_DIR/etcd.db"
 kubectl -n beacon exec beacon-postgres-1 -c postgres -- pg_dumpall > "$BACKUP_DIR/beacon.sql")
ls -lh "$BACKUP_DIR"
grep -c 'PostgreSQL database cluster dump complete' "$BACKUP_DIR/beacon.sql"
```

Expect: both files are non-empty and `grep` prints `1`.

## Steps

### 1. Drain the node (Disruptive)

```bash
kubectl drain "$NODE" --ignore-daemonsets --delete-emptydir-data --timeout=15m
```

Expect: `node/k-worker-ai-1 drained`. Longhorn's `instance-manager` pod refuses
eviction at first and should be released once Longhorn sees the node is
cordoned. A dry run cannot show that and retries forever, so do not use one.

If it times out, stop and check Longhorn. Do not force it.

### 2. Upgrade one version at a time (Disruptive, three reboots)

Run this once for each version, in order: `v1.10.9`, `v1.11.6`, `v1.12.12`.

```bash
VERSION=v1.10.9
talosctl -n "$NODE_IP" upgrade --drain=false --image "$IMAGE:$VERSION"
```

Check before starting the next version:

```bash
kubectl cordon "$NODE"
kubectl wait --for=condition=Ready "node/$NODE" --timeout=10m
talosctl -n "$NODE_IP" version --short
talosctl -n "$NODE_IP" get extensions
talosctl -n "$NODE_IP" ls /dev/kfd
talosctl -n "$NODE_IP" ls /dev/dri
```

Expect: the server reports `$VERSION`; `amdgpu`, `iscsi-tools` and
`util-linux-tools` are listed; `/dev/kfd` and `renderD128` exist. `cordon` is
repeated in case the upgrade uncordoned the node.

### 3. Record the installer in the machine config

From the repository root, with the `v1.12.12` patch merged:

```bash
talosctl -n "$NODE_IP" patch mc --patch @talos/patches/nodes/k-worker-ai-1/installer.yaml
```

### 4. Return the node to service

```bash
kubectl uncordon "$NODE"
kubectl -n lemonade rollout status deploy/lemonade-app --timeout=15m
```

Repeat the storage check until it prints nothing.

## Verify

The GPU can be activated:

```bash
kubectl -n lemonade exec deploy/lemonade-app -c lemonade -- \
  /opt/lemonade/.cache/lemonade/bin/loom/releases/v0.3.0/amdf-info --activate
```

Expect: no `device_create: unsupported` and no `Activation: FAILED`.

The model is loaded:

```bash
kubectl -n lemonade exec deploy/lemonade-app -c lemonade -- \
  curl -s http://127.0.0.1:13305/api/v1/health | jq '.all_models_loaded, .pinned_models.llm'
```

Expect: `Qwen4-35B-A3B-Loom` is listed and the pinned count is `1`.

The model answers:

```bash
kubectl -n lemonade exec deploy/lemonade-app -c lemonade -- \
  curl -s http://127.0.0.1:13305/api/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen4-35B-A3B-Loom","messages":[{"role":"user","content":"Reply with OK only."}]}' |
  jq '.choices[0].message.content'
```

Then send one message through Orca and one through Discord to cover LiteLLM.

If the node is healthy but Loom still fails, keep the upgrade and treat Loom as
a separate problem.

## Roll back

A node that fails to boot returns to its previous version by itself. To go back
one version by hand (**Disruptive**):

```bash
talosctl -n "$NODE_IP" rollback
```

Talos keeps only the previous version, so after the last upgrade this returns
to v1.11.6, not v1.10.1. Loom does not work on v1.11.6.

## Log

| Date | Entry |
|---|---|
| 2026-12-27 | Planned. Installer images resolve and the machine config patch passes a dry run. The drain, upgrades and rollback have not been run |
