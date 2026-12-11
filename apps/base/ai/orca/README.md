# Orca: pairing-first rollout

This rollout deliberately enables only a headless Orca runtime. No GitHub credentials, repository checkout, public HTTPRoute, or relay are configured. The GitHub ExternalSecret file is staged but excluded from the release Kustomization.

## After merging PR #159

Make sure your local `kubectl` context points to the homelab cluster and install the [Orca macOS desktop app](https://orca.dev/docs/install).

```sh
kubectl -n orca get helmrelease orca
kubectl -n orca get pods -l app.kubernetes.io/name=orca
POD="$(kubectl -n orca get pod -l app.kubernetes.io/name=orca -o jsonpath='{.items[0].metadata.name}')"
kubectl -n orca wait --for=condition=Ready "pod/$POD" --timeout=300s
```

Terminal 1: forward *the pod* to the MacBook. Keep it open throughout the session:

```sh
kubectl -n orca port-forward "pod/$POD" 6768:6768 --address 127.0.0.1
```

Terminal 2: generate a one-time desktop pairing link **inside the running Orca container**, specifying the address reachable by the MacBook through the port-forward:

```sh
kubectl -n orca exec "$POD" -- orca-ide pair --address 127.0.0.1
```

Paste the resulting access link into Orca on macOS: **Settings → Remote Orca Servers → Add server**. Keep the link private; it authorizes access to the runtime. Leave the port-forward running while you use the remote server. It is normal for reconnection to fail if that forward terminates; restart the same forward to reconnect. Do not share the local loopback URL with another laptop.

For an initial check, verify that the remote server appears, a session can be opened without GitHub authentication, and a simple file can be created in the empty `/workspace` PVC. Restart the pod and verify the pairing and file are retained. Avoid signing into agents or attaching real projects until isolation is reviewed.

## Troubleshooting

```sh
kubectl -n orca describe pod "$POD"
kubectl -n orca logs "$POD" -c orca --tail=100
kubectl -n orca exec "$POD" -- orca-ide --help
kubectl -n orca get pvc
```

The pod listens at `127.0.0.1:6768` **inside the container**, so its startup/readiness/liveness probes use local Node socket tests instead of kubelet TCP probes from the pod IP. Do not change to `0.0.0.0` to work around pairing problems: that exposes the runtime to other cluster pods. No NetworkPolicy is assumed.

Mobile pairing via Orca Relay is **not** part of this phase. The local port-forward is for one MacBook. The image contains agent CLIs, but no GitHub token is mounted or injected; those CLIs must be separately authenticated before doing real coding work.
