# Orca: pairing-first rollout

Orca is reachable on the private network through the HTTP-only envoy-internal gateway at `ws://orca.j6n.internal:80`. No public route, relay, or GitHub credentials are configured. The GitHub ExternalSecret remains excluded from the release Kustomization.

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
