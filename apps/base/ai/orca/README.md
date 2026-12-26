# Orca: pairing-first rollout

Orca is reachable on the private network through the HTTP-only envoy-internal gateway at `ws://orca.j6n.internal:80`. No public route or relay is configured. GitHub credentials are read from 1Password by ExternalSecret and made available to the remote session.

## Desktop pairing

After Flux reconciles, check the pod, service and route:

```sh
kubectl -n orca get pods,svc,httproute
kubectl -n orca describe httproute orca-internal
POD="$(kubectl -n orca get pod -l app.kubernetes.io/name=orca -o jsonpath='{.items[0].metadata.name}')"
kubectl -n orca wait --for=condition=Ready "pod/$POD" --timeout=300s
kubectl -n orca exec "$POD" -- orca-ide pair --environment local --address ws://orca.j6n.internal:80
```

Paste the access link into Orca Desktop: **Settings → Remote Orca Servers → Add server**. Treat it like a password. No port-forward is required. Verify the printed endpoint uses the internal hostname and gateway port, not localhost or backend port 6768.

Check DNS from the desktop, route Accepted and ResolvedRefs conditions, successful authenticated WebSocket pairing, rejection of unpaired RPC access, and reconnect after a pod restart. Verify a test file in /workspace survives the restart. Do not attach real projects or credentials until these checks pass.

## Security

The runtime now binds to 0.0.0.0:6768 so Envoy can reach it. The service is ClusterIP and the route is private only. --refuse-public remains enabled, but is not a substitute for network isolation: the proxy and other cluster pods may have private source addresses. No enforced NetworkPolicy is assumed. The internal gateway is HTTP-only, so do not assume transport TLS; use only a trusted LAN/private network and verify Orca's application-level protection before adding credentials. Roll back this change if authentication or transport validation fails.

The existing home and workspace PVCs remain unchanged. Mobile relay pairing is out of scope.

## Codex via LiteLLM

The orca-litellm ExternalSecret reads the credential field of the
litellm-orca 1Password item. Use a virtual key restricted to intended
models, with no admin or MCP access. GitHub credentials remain disabled.
The init container seeds ~/.codex/config.toml only if absent; existing
configurations must be reviewed manually against the orca-codex ConfigMap.
Later ConfigMap changes do not overwrite the PVC. Restart the pod after
key rotation. Do not print the key.

After pairing and transport security checks, verify:
```sh
kubectl -n orca get externalsecret orca-litellm
kubectl -n orca rollout status deployment/orca-app
kubectl -n orca exec deployment/orca-app -- sh -c 'test -n "$LITELLM_API_KEY" && codex --version'
kubectl -n orca exec deployment/orca-app -- sh -c 'cd /workspace && codex exec --skip-git-repo-check "Reply with OK only; do not modify files."'
```

Validate streaming and tool calls before attaching projects. Subscription
OAuth validity, provider compatibility and virtual-key scope need live
verification. Confirm current subscription terms before using the proxy.

## GitHub credentials

The 1Password item `jarvisctl-gh` supplies the token
from its `pat` field. ExternalSecret publishes it as `GH_TOKEN` in the `orca`
namespace.
The token is optional at startup so Orca remains available before External
Secrets syncs it; once the secret appears or changes, Reloader restarts the pod. The token
is available to GitHub CLI commands in the session. Git's environment config
uses `gh auth git-credential` for GitHub HTTPS URLs, without writing credentials
or Git configuration to the persistent home volume. Missing credentials do not
block Orca startup; GitHub operations need the ExternalSecret to have synced.
Use a fine-grained token limited to the repositories and permissions the
remote session needs. The value is not stored in this repository or in the
persistent home volume.

## Pi via LiteLLM (preferred)

Select Pi and the system-default account in Orca, then choose the LiteLLM provider and GPT-6.2 Sol. The catalog is mounted read-only; restart the pod after catalog changes. Default settings are seeded only if absent. Existing settings and Codex configuration are preserved. Pi uses the existing scoped LITELLM_API_KEY and the Responses API. No native OpenAI login is needed. Pi does not provide Codex-equivalent command sandboxing; keep credentials scoped and use trusted projects only.

Smoke test (after checking the key and rollout):
```sh
kubectl -n orca exec deployment/orca-app -- sh -c 'cd /workspace && pi --provider litellm --model chatgpt/gpt-6.2-sol -p "Reply with OK only; do not modify files."'
```
Validate streaming, tool calls, Orca account selection and model availability before attaching projects.

## Software factory bots

The durable Coordinator and independent Reviewer definitions, ephemeral worker profile, and production delivery are documented in [bots/README.md](bots/README.md).


## Ejentchi — read-only agent companion

Internal dashboard: http://ejentchi.j6n.internal. The candidate image was built
and pushed by [Ejentchi's Container workflow](https://github.com/thanoslabs/ejentchi/actions/runs/51870108618)
and is pinned to its verified multi-architecture index digest. Review and merge
[Ejentchi PR #2](https://github.com/thanoslabs/ejentchi/pull/2) first.

**Rollout prerequisite:** the package was published from a private repository.
Confirm the cluster can pull the exact image before merging this change.
The manifest expects an `orca/ejentchi-ghcr` Secret of type
`kubernetes.io/dockerconfigjson`, provisioned separately through the
cluster's 1Password/ExternalSecret pattern (or remove that reference if
node-level authenticated pulls have already been verified). Use a package
read-only credential with access to the Ejentchi package; never reuse Orca's
agent credentials or commit registry credentials. Confirm pull access using
an expendable preflight pod with that image and pull secret, then delete the
preflight pod. Do not make the package public without an explicit decision.

The two containers share Orca's pod and therefore its network namespace.
The trusted collector (UID 1000, owner-level Orca socket credential) mounts
only the private Orca profile read-only, calls the fixed local worktree
snapshot RPC, and writes scrubbed observations to a size-limited emptyDir.
The web container (UID 10001, no Orca profile, workspace, service-account
token, or credentials) reads that volume read-only. It serves GET/HEAD only,
with an exact allowed Host and no public route. Neither sidecar modifies
Orca work or accepts browser commands. The collector's RPC token itself is
**not** read-only; only the collector implementation is. Keep the image
and trusted runtime owner isolated from untrusted code. No additional
network policy or authentication is assumed; use trusted LAN/VPN access.

This changes the existing Recreate pod template. Schedule the single Orca
restart around agent activity; an unpullable/broken sidecar may prevent the
pod from becoming ready. No new PVCs or changes to existing PVC sizes.

After pull access is confirmed and the PR merged:

```sh
kubectl -n orca rollout status deployment/orca-app --timeout=300s
kubectl -n orca get pods,svc,httproute
kubectl -n orca logs deployment/orca-app -c ejentchi-collector
kubectl -n orca describe httproute ejentchi-internal
curl -fsS http://ejentchi.j6n.internal/healthz
curl -fsS http://ejentchi.j6n.internal/api/snapshot |
  jq '{mode, connected:.snapshot.connected, partial:.snapshot.partial, sessions:(.snapshot.workloads|length)}'
```

Confirm the running Orca version matches the source-audited v1.4.302,
the dashboard changes while a harmless test agent works/waits/completes,
and the disconnected state never shows a false idle. Collector logs contain
only coarse observation status; never print the upstream metadata/token or
raw worktree RPC response. If the collector stays unavailable, check the
actual profile path and owner-only permissions without dumping metadata.
Roll back the sidecar containers, snapshot volume, Service and Route if
needed; Orca's persistent data remains intact.
