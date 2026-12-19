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

## Codex with ChatGPT

The digest-pinned Orca image includes Codex CLI 0.163.0, installed at image
build time. `CODEX_HOME=/home/node/.codex-chatgpt` lives on the existing
`orca-home` PVC. The init container creates it with mode 0700 and seeds its
configuration only if absent; subsequent ConfigMap edits do not update an
existing configuration. The seed selects `gpt-6.3-astra`, requires ChatGPT
login, and stores credentials in the private home as a file. Credentials are
never supplied through Git or a ConfigMap.

All Orca bots and workers run as the same Unix user and share this one login.
This avoids repeated device logins and token refresh conflicts between copied
credentials, but it is not a per-bot security boundary: any process with access
to the home PVC can use the account. Use separate pods, Unix identities and
PVCs for mutually untrusted bots. Protect PVC backups and restrict pod exec and
volume access as account credentials; deleting a bot does not revoke the login.

After pairing and transport security checks, the owner can sign in once from
an interactive terminal, without sharing the device code:

```sh
kubectl -n orca exec -it deployment/orca-app -- codex login --device-auth
kubectl -n orca exec deployment/orca-app -- codex login status
kubectl -n orca exec -it deployment/orca-app -- codex -m gpt-6.3-astra
```

Complete the displayed device flow in a browser. In the interactive session,
use `/model` to inspect the available models. Model availability depends on the
account and plan; verify that the requested model is selectable and responds.
Repeat login if the session expires or is revoked. See the [OpenAI authentication
documentation](https://developers.openai.com/codex/auth).

## Codex via LiteLLM

The orca-litellm ExternalSecret reads the credential field of the
litellm-orca 1Password item. Use a virtual key restricted to intended
models, with no admin or MCP access. GitHub credentials remain disabled.
The init container seeds ~/.codex/config.toml only if absent; existing
configurations must be reviewed manually against the orca-codex ConfigMap.
Later ConfigMap changes do not overwrite the PVC. Restart the pod after
key rotation. Do not print the key.

Select the existing LiteLLM home explicitly with `CODEX_HOME=/home/node/.codex`
when launching Codex via LiteLLM. After pairing and transport security checks, verify:
```sh
kubectl -n orca get externalsecret orca-litellm
kubectl -n orca rollout status deployment/orca-app
kubectl -n orca exec deployment/orca-app -- sh -c 'test -n "$LITELLM_API_KEY" && CODEX_HOME=/home/node/.codex codex --version'
kubectl -n orca exec deployment/orca-app -- sh -c 'cd /workspace && CODEX_HOME=/home/node/.codex codex exec --skip-git-repo-check "Reply with OK only; do not modify files."'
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
