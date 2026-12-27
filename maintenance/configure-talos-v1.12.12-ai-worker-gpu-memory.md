# Configure Talos v1.12.12 for more GPU memory (AI worker)

| | |
|---|---|
| Status | planned |
| From → to | GPU limit 67 GB → 120 GB, Loom budget 60 GB → 100 GB |
| Nodes | `k-worker-ai-1` |
| Expected impact | One drain and reboot. Qwen4 loads but does not answer from the merge until the reboot |

## Why

The GPU shares the node's 128 GiB of memory, but the kernel lets it map only
half by default. `ttm.pages_limit=29360128` raises that to 112 GiB (120 GB).
The setting is part of the Talos image, so it needs a new schematic and a
reinstall of the same version.

About 14 GB stays outside the GPU limit. Do not remove that margin: memory the
GPU holds cannot be reclaimed, so running out can lock up the node.

## Before you start

- [ ] The PR with the new schematic and the 100 GB Loom budget is merged
- [ ] No other maintenance is running

Run every block in the same shell, on a computer that will stay awake.

```bash
NODE=k-worker-ai-1
NODE_IP=$(kubectl get node "$NODE" -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}')
SCHEMATIC=369a9cbb5884455cad97ce2246d610db286500cabbf1bf4aa263ac1df82d2420
IMAGE=factory.talos.dev/metal-installer/$SCHEMATIC:v1.12.12
curl -sL -o /dev/null -w "%{http_code}\n" \
  -H 'Accept: application/vnd.oci.image.index.v1+json' \
  "https://factory.talos.dev/v2/metal-installer/$SCHEMATIC/manifests/v1.12.12"
kubectl -n longhorn-system get volumes.longhorn.io -o json |
  jq -r '.items[] | select(.status.state == "attached" and .status.robustness != "healthy")
    | "\(.metadata.name) \(.status.robustness)"'
```

Expect: `200` and no unhealthy volumes.

## Steps

### 1. Drain the node (Disruptive)

```bash
kubectl drain "$NODE" --ignore-daemonsets --delete-emptydir-data --timeout=15m
```

Expect: `node/k-worker-ai-1 drained`. Longhorn's `instance-manager` refuses
eviction for up to a minute first.

### 2. Reinstall with the new image (Disruptive, one reboot)

```bash
talosctl -n "$NODE_IP" upgrade --drain=false --image "$IMAGE"
kubectl cordon "$NODE"
kubectl wait --for=condition=Ready "node/$NODE" --timeout=10m
talosctl -n "$NODE_IP" read /proc/cmdline | grep -o 'ttm.pages_limit=[0-9]*'
talosctl -n "$NODE_IP" get extensions
```

Expect: `ttm.pages_limit=29360128`, and `amdgpu`, `iscsi-tools` and
`util-linux-tools` are listed.

### 3. Record the installer in the machine config

From the repository root, on an up-to-date `main`:

```bash
talosctl -n "$NODE_IP" patch mc --patch @talos/patches/nodes/k-worker-ai-1/installer.yaml
```

### 4. Restore the Longhorn node plugins

Follow step 4 of the [AI worker upgrade](upgrade-talos-v1.12.12-ai-worker.md#4-restore-the-longhorn-node-plugins).

### 5. Return the node to service

```bash
kubectl uncordon "$NODE"
kubectl -n lemonade rollout status deploy/lemonade-app --timeout=15m
```

## Verify

```bash
kubectl -n lemonade exec deploy/lemonade-app -c lemonade -- \
  cat /sys/class/drm/card0/device/mem_info_gtt_total
kubectl -n lemonade logs deploy/lemonade-app -c model-reserver --tail=3
```

Expect: about `120259084288`, and `loaded and pinned Qwen4-35B-A3B-Loom`.

Then check that:

- [ ] A chat and a tool call through LiteLLM succeed
- [ ] Four long prompts sent at once all finish
- [ ] The node stays Ready with memory to spare: `kubectl top node k-worker-ai-1`
- [ ] Longhorn volumes are healthy again

## Roll back

`talosctl rollback` returns to the previous image, with the 67 GB limit. Set
Loom's budget back to `60000000000` as well, or requests will hang.

```bash
talosctl -n "$NODE_IP" rollback
```

## Log

| Date | Entry |
|---|---|
| 2026-12-27 | Planned. The installer image resolves. Nothing has been run on the node |
