# CLAUDE.md

## Purpose

A personal homelab Kubernetes cluster managed via GitOps. Used for learning and running self-hosted apps (media, observability, identity, AI tooling, etc.).

## Tech stack

- **GitOps**: Flux (flux-operator + flux-instance pattern), version pinned in `.tool-versions`
- **Manifests**: Kustomize overlays referencing reusable base modules
- **Secrets**: External Secrets Operator backed by 1Password Connect
- **Networking / ingress**: Envoy Gateway, Istio, Cloudflare Tunnel, external-dns
- **Storage**: Longhorn, CSI NFS, Volsync (backup/restore)
- **Databases**: CloudNativePG, Dragonfly
- **Observability**: Victoria Metrics k8s stack, Victoria Logs, Grafana Operator, Gatus, Goldpinger
- **Policy**: Gatekeeper, OPA
- **Identity**: Authentik

## Structure

- `apps/base/` — reusable per-app Kustomize bases (HelmRelease + resources)
- `clusters/homelab/apps/` — per-cluster overlays that wire bases into namespaces
- `clusters/homelab/repos/` — Flux `HelmRepository` (`helm/`) and `OCIRepository` (`oci/`) sources
- `components/` — shared building blocks (e.g. `postgres`, `dragonfly`) composed into apps
- `dashboards/` — Grafana dashboards organized by domain (kubernetes, observability, storage, fitness, system)
- `apps/base/flux-system/` — Flux operator + instance + monitoring bootstrap
- `talos/` — node machine configuration: `patches/` applied with `talosctl`, `secrets/` SOPS-encrypted. Never reconciled by Flux; the cluster syncs only `clusters/homelab`
- `maintenance/` — runbooks and logs for hands-on work such as node upgrades. Never reconciled by Flux
- `terraform/` — OpenTofu roots (e.g. `github-pages`: GitHub Pages custom domains; their DNS records stay with external-dns as DNSEndpoints). Not Kustomize: each root is planned/applied in-cluster by a tofu-controller `Terraform` CR in `apps/base/tofu-controller/workspaces/`, with credentials from 1Password via ExternalSecret

## Conventions

- Each app base has `kustomize.yaml` defining Flux `Kustomization`(s) with explicit `dependsOn` chains; the cluster overlay only adds namespace + common labels
- Helm charts are pulled via Flux `HelmRepository`/`OCIRepository` defined in `clusters/homelab/repos/`, then referenced by `HelmRelease` in `apps/base/<app>/release/`
- An app without an upstream chart of its own is deployed with our generic chart: `chart: generic` from the `thanoslabs` `HelmRepository` (`clusters/homelab/repos/helm/thanoslabs.yaml`), at its latest version (0.4.1). Its values are plain Kubernetes manifests keyed by kind (`deployments`, `services`, `configmaps`, ...), each named `<release>-<key>` (so `services.app` of release `foo` is the Service `foo-app`), and the chart adds no labels: set selectors and the labels they match yourself, or under `values.metadata.labels`. Do not start a new app on `app-template`; the releases already on it stay until they are migrated
- Secrets never committed: managed through ExternalSecret resources pulling from 1Password Connect
- Third-party container images are pinned by digest as well as tag (`tag@sha256:<digest>`, or the chart's separate digest/sha value), so a retagged or re-pushed upstream image cannot change what runs. Use the multi-arch index digest (`docker buildx imagetools inspect <image>:<tag>`), not a single-platform manifest. OCI chart sources are pinned the same way with `spec.ref.digest`
- Renovate + a scheduled GitHub Action (`.github/workflows/update_flux.yaml`) keep Flux components current via PRs
- New user-facing services are registered on homepage and gatus by annotating their `HTTPRoute`, never by editing either app's config — see Dashboard registration below

## Maintenance runbooks

Work that needs a person to run commands, reboot a node or accept downtime gets a runbook in `maintenance/`, written before the work starts. Follow `maintenance/README.md`; in short:

- Name it `<action>-<target>-<version>[-<scope>].md`, e.g. `upgrade-talos-v1.12.12-ai-worker.md`, start from `maintenance/TEMPLATE.md`, and add it to the index
- Lead with exact commands and the expected result of each. Mark disruptive steps, and get approval before running them
- Update the status and log as the work happens, including anything that differed from the plan
- This repo is public: no credentials, machine configs, backups, IPs or unreviewed command output. Use node names and look addresses up at run time

## Dashboard registration

Every user-facing service is registered on both dashboards through annotations on its `HTTPRoute` — never by editing homepage's or gatus's own config. Both discover cluster-wide and are annotation-gated, so a route carrying the block below appears on both without touching either app.

- **Gatus**: a `gatus-sidecar` container (`ghcr.io/home-operations/gatus-sidecar`, run with `--enable-service --enable-httproute`) watches Services and HTTPRoutes and writes `/dynamic-config/gatus-sidecar.yaml`; gatus merges every yaml in that directory with its static config
- **Homepage**: homepage 2.1.x gateway-api discovery reads `gethomepage.dev/*` off HTTPRoutes, via a cluster-scoped read-only ClusterRole

Canonical block for a new internal route:

```yaml
metadata:
  annotations:
    gatus.home-operations.com/enabled: "true"
    # Discovered by homepage from this route; group mirrors the gatus
    # endpoint below, so the two dashboards stay in step.
    gethomepage.dev/enabled: "true"
    gethomepage.dev/name: Bazarr
    gethomepage.dev/group: Media
    gethomepage.dev/icon: bazarr.png
    # Without this homepage looks for app.kubernetes.io/name=<the
    # display name above> and renders 'not found' when it misses.
    gethomepage.dev/pod-selector: app.kubernetes.io/instance=bazarr
    # sidecar defaults HTTPRoutes to https; envoy-internal is http-only
    gatus.home-operations.com/endpoint: |
      group: Media
      url: http://bazarr.j6n.internal
```

Failure modes worth knowing, each of which renders a healthy service as broken or absent:

- `gethomepage.dev/pod-selector` is not optional. Omit it and homepage falls back to `app.kubernetes.io/name=<display name>`, which misses whenever the display name is not the chart name (`qBittorrent` vs `qbittorrent`, `LiteLLM` vs `litellm`) and renders 'not found'
- `gatus.home-operations.com/endpoint` is required on `envoy-internal` routes: the sidecar defaults to `https` and `envoy-internal` has no TLS listener, so a discovered endpoint without the override reports permanently down
- `gethomepage.dev/group` should match a key in homepage's `layout` (`apps/base/homepage/release/configmap.yaml`) — unlisted groups still render, just after the listed ones — and should equal the gatus `group:` so the two dashboards agree
- The route only registers the tile. Widgets that pull live data (queue depth, disk usage) are separate config and generally need an API key via ExternalSecret — a tile can render fine while its widget is unconfigured
