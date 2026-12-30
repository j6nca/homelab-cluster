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

Select Pi and the system-default account in Orca, then choose LiteLLM (local + subscription). **Qwen4 35B A3B (local)** is the default for the system Pi account. Choose GPT-6.2 Sol (or another GPT subscription model) explicitly for hosted inference. Both use the existing scoped `LITELLM_API_KEY` and the in-cluster LiteLLM endpoint. The GPT models use the Responses API; local Qwen4 overrides this per model to Chat Completions. Qwen4 is configured with a 131,072-token context and a 16,384-token completion limit; thinking uses the server's default behavior rather than OpenAI reasoning-effort levels.

The `litellm-orca` virtual key must permit `lemonade/qwen4-35b-a3b` in addition to the intended GPT models. If it has a model allowlist, update the existing key in the LiteLLM admin UI; no new secret or master key is required. Qwen3.8 is intentionally not listed because Lemonade pins Qwen4 and supports only one loaded model; it is a manual rollback route.

The catalog is mounted read-only via subPath. Reloader should restart the Orca pod when the ConfigMap changes; if it does not, restart the deployment during an idle window. The init container seeds Qwen4 for a new Pi home or migrates the existing system Pi default once (using a marker in the persistent Pi agent directory). All other settings are preserved, and subsequent user changes to the Pi default survive restarts. An invalid settings.json is left untouched and reported in init logs; correct it manually. Existing Orca session, project, or account-specific model overrides may take precedence; choose the CLI/default model in Orca to use the new default. Codex's own default is unchanged. No native OpenAI login is needed for Pi. Pi does not provide Codex-equivalent command sandboxing; keep credentials scoped and use trusted projects only.

Smoke test (after checking the key and rollout):
```sh
kubectl -n orca exec deployment/orca-app -- sh -c 'cd /workspace && pi --provider litellm --model chatgpt/gpt-6.2-sol -p "Reply with OK only; do not modify files."'
```
For Qwen4, verify the same virtual key sees the local alias and test Pi directly:
```sh
kubectl -n orca exec deployment/orca-app -c orca -- sh -c 'curl -fsS -H "Authorization: Bearer $LITELLM_API_KEY" http://litellm.litellm.svc.cluster.local:4000/v1/models | jq -e ".data | any(.id == \"lemonade/qwen4-35b-a3b\")"'
kubectl -n orca exec deployment/orca-app -c orca -- sh -c 'cd /workspace && pi --provider litellm --model lemonade/qwen4-35b-a3b -p "Reply with OK only; do not modify files."'
```

Validate streaming, a harmless tool call, Orca account selection, and both local and subscription model availability before attaching projects. A 401/403 or missing Qwen entry in the API listing points to virtual-key scope, proxy access, or the live LiteLLM catalog, rather than the Pi catalog.

## Claude Code

The Orca image does not include Claude Code, so the `claude-install` init
container downloads a version- and checksum-pinned build (about 320 MB) into an
emptyDir on each pod start, mounted read-only at `/usr/local/bin/claude`. If the
download or checksum fails, Orca still starts and `claude` prints an error;
check the init logs and restart the pod. Auto-update is disabled. To upgrade,
change `version` and `sha256` together in `release/helmrelease.yaml`, using
`platforms.linux-x64.checksum` from
`https://downloads.claude.ai/claude-code-releases/<version>/manifest.json`.

Claude Code connects directly to Anthropic, not through LiteLLM. No credential
is supplied by GitOps: after rollout, sign in once from an interactive terminal
and complete the browser flow.

```sh
kubectl -n orca logs deployment/orca-app -c claude-install
kubectl -n orca exec deployment/orca-app -c orca -- claude --version
kubectl -n orca exec -it deployment/orca-app -c orca -- claude auth login
kubectl -n orca exec deployment/orca-app -c orca -- sh -c 'cd /workspace && claude -p "Reply with OK only; do not modify files."'
```

The login is stored under `/home/node/.claude` on the `orca-home` PVC and
survives restarts. Every agent in the pod runs as the same Unix user and can
read it, so treat PVC backups and pod exec access as account credentials.

## Software factory bots

The durable Coordinator and independent Reviewer definitions, ephemeral worker profile, and production delivery are documented in [bots/README.md](bots/README.md).

## Ejentchi — read-only agent companion

Dashboard: http://ejentchi.j6n.internal. For a dedicated display use
http://ejentchi.j6n.internal/?view=companion. The HTTPRoute attaches only to
`envoy-internal`; external-dns's existing UniFi provider creates the internal
DNS record. Homepage and Gatus discover the route via annotations. Gatus
checks web liveness, not the Orca observation status.

Both containers use the immutable multi-architecture digest from
[Ejentchi 0.0.18](https://github.com/thanoslabs/ejentchi/releases/tag/0.0.18).
**Before merging:** make the GHCR package public (or arrange a separately
approved authenticated image-pull configuration). This rollout assumes a public
package and adds no pull secret. Making the source repository public is not
enough. Verify an anonymous pull of the exact pinned image; for example,
from a machine with Docker, using an empty Docker config:

```sh
config="$(mktemp -d)"
DOCKER_CONFIG="$config" docker pull ghcr.io/thanoslabs/ejentchi:0.0.18@sha256:a74a0641761d9e193841891a84f71e1313d9ff200fb57f90a00794e7945b2ff9
rm -rf "$config"
```

Confirm the command reports a successful pull before proceeding. Optionally
verify node-level pull access with an expendable pod in the `orca` namespace:

```sh
kubectl -n orca run ejentchi-image-preflight --restart=Never --image-pull-policy=Always \
  --image=ghcr.io/thanoslabs/ejentchi:0.0.18@sha256:a74a0641761d9e193841891a84f71e1313d9ff200fb57f90a00794e7945b2ff9 --command -- node --version
kubectl -n orca wait --for=jsonpath='{.status.phase}'=Succeeded pod/ejentchi-image-preflight --timeout=120s
kubectl -n orca delete pod ejentchi-image-preflight
```

The two sidecars share Orca's network namespace. The trusted collector (UID
1000, owner-level Orca socket credential) mounts only the private Orca profile
read-only, calls the fixed local worktree snapshot RPC, and writes scrubbed
observations to a size-limited emptyDir. The web container (UID 10001, no Orca
profile, workspace, service-account token, or credentials) reads that volume
read-only. It accepts GET/HEAD only, checks an exact Host allowlist, has no
public route, and cannot execute agents. Project names remain pseudonymous by
default. Neither sidecar sends browser commands to Orca. The collector's RPC
token is **not** read-only; only the collector implementation is. Use trusted
LAN/VPN access: no additional network isolation or dashboard authentication is
assumed.

This changes the existing Recreate pod template, so plan **one Orca restart**
when no critical sessions are active. An unpullable image would block the
replacement pod; an unavailable observation must not fail the web liveness
probe. No changes to existing PVCs, persistent credentials or Orca's original
service are required. The existing profile directory is made owner-only before
mounting its subPath; no runtime metadata contents are modified.

After verifying the image pull and merging:

```sh
kubectl -n orca rollout status deployment/orca-app --timeout=300s
kubectl -n orca get pods,svc,httproute
kubectl -n orca logs deployment/orca-app -c ejentchi-collector
kubectl -n orca describe httproute ejentchi-internal
curl -fsS http://ejentchi.j6n.internal/healthz
curl -fsS http://ejentchi.j6n.internal/api/snapshot |
  jq '{mode, connected:.snapshot.connected, partial:.snapshot.partial, sessions:(.snapshot.workloads|length)}'
```

Verify the running Orca version against the source-audited v1.4.302, and
compare workload counts when a harmless test agent works, waits, and completes.
Check that observation loss never reports a false idle. If the collector remains
unavailable, verify the actual profile path, socket location and owner-only
permissions without printing raw metadata, tokens or RPC responses. Roll back
by reverting the sidecar, snapshot volume, Service and HTTPRoute changes in
GitOps; Orca's persistent data remains intact.
