---
name: add-app
description: Scaffold a new application on the thanoslabs generic chart for this home-ops repository
---

# Add New Application

This skill scaffolds a new application for this repository's Flux layout.

## Repository-specific assumptions

- Base app manifests live in `kubernetes/apps/base/<namespace>/<app>/`
- Cluster overlays live in `kubernetes/apps/<cluster>/<namespace>/`
- Flux app manifests are named `kubernetes/apps/<cluster>/<namespace>/<app>.yaml`
- Namespace and shared repositories come from `kubernetes/components/namespace`
- Apps without a chart of their own use the `generic` chart from the `thanoslabs` `HelmRepository` (`spec.chart.spec`, version 0.4.1); never `app-template`
- Secrets use `external-secrets` with the `onepassword` `ClusterSecretStore`

## Workflow

### Step 1: Collect application details

Use the `question` tool to gather:

1. App name
2. Namespace/category, such as `downloads`, `media`, or `self-hosted`
3. Target cluster or clusters: `main`, `utility`, and/or `test`
4. Image repository
5. Image tag **and** digest (always both: third-party images are pinned as `tag@sha256:<index digest>`)
6. Primary service port
7. Whether the app needs `ExternalSecret`
8. Whether the app needs persistence
9. Whether the app needs ingress or gateway route
10. Any Flux `dependsOn` entries for the cluster overlay manifest

Always ask for confirmation before writing files.

### Step 2: Inspect neighboring apps

Before generating files:

1. Read 1-2 existing apps in the same namespace.
2. Prefer matching the local patterns for probes, persistence, routes, and secret templates.
3. If the namespace overlay does not exist for a requested cluster, ask the user how they want to proceed.

### Step 3: Create the base app directory

Create:

`kubernetes/apps/base/<namespace>/<app>/`

At minimum, create:

- `kustomization.yaml`
- `helmrelease.yaml`

Optionally create:

- `externalsecret.yaml`
- other app-specific manifests such as `prometheusrule.yaml`, `configmap.yaml`, or `pvc.yaml`

### Step 4: Generate base app files

#### `kubernetes/apps/base/<namespace>/<app>/kustomization.yaml`

```yaml
---
# yaml-language-server: $schema=https://json.schemastore.org/kustomization
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ./helmrelease.yaml
```

Add `./externalsecret.yaml` only if secrets are needed. Add other resource files only when required.

#### `kubernetes/apps/base/<namespace>/<app>/helmrelease.yaml`

```yaml
---
# yaml-language-server: $schema=https://thanoslabs.github.io/k8s-schemas/helm.toolkit.fluxcd.io/helmrelease_v2.json
apiVersion: helm.toolkit.fluxcd.io/v2
kind: HelmRelease
metadata:
  name: <app>
spec:
  chart:
    spec:
      chart: generic
      version: 0.4.1
      sourceRef:
        kind: HelmRepository
        name: thanoslabs
        namespace: flux-system
  interval: 15m
  dependsOn: []
  values:
    # The chart adds no labels of its own; selectors match these.
    metadata:
      labels:
        app.kubernetes.io/name: <app>
        app.kubernetes.io/instance: <app>
    deployments:
      # Rendered as <app>-app
      app:
        spec:
          replicas: 1
          selector:
            matchLabels:
              app.kubernetes.io/name: <app>
              app.kubernetes.io/instance: <app>
          template:
            metadata:
              labels:
                app.kubernetes.io/name: <app>
                app.kubernetes.io/instance: <app>
            spec:
              securityContext:
                fsGroup: 1000
                fsGroupChangePolicy: OnRootMismatch
                runAsGroup: 1000
                runAsNonRoot: true
                runAsUser: 1000
                seccompProfile:
                  type: RuntimeDefault
              containers:
                - name: <app>
                  # tag says which release; the digest is what actually gets pulled
                  image: <image-repository>:<image-tag>@sha256:<multi-arch index digest>
                  ports:
                    - name: http
                      containerPort: <port>
                  livenessProbe:
                    tcpSocket:
                      port: http
                  readinessProbe:
                    tcpSocket:
                      port: http
                  resources:
                    requests:
                      cpu: 10m
                  securityContext:
                    allowPrivilegeEscalation: false
                    capabilities:
                      drop: [ALL]
                    readOnlyRootFilesystem: true
    services:
      # Rendered as <app>-app: point routes and other references at that name
      app:
        spec:
          type: ClusterIP
          selector:
            app.kubernetes.io/name: <app>
            app.kubernetes.io/instance: <app>
          ports:
            - name: http
              port: <port>
              targetPort: http
              protocol: TCP
```

The chart is `thanoslabs/generic`: its values are plain Kubernetes manifests keyed by kind (`deployments`, `services`, `configmaps`, `persistentVolumeClaims`, ...), and it supplies `apiVersion`, `kind` and `metadata.name` (`<release>-<key>`). Adjust the template to match local patterns in the same namespace. Add `env`, `envFrom`, volumes, other kinds or extra manifests only when needed. If the upstream project publishes a chart of its own, prefer it and add its source under `clusters/homelab/repos/`.

#### `kubernetes/apps/base/<namespace>/<app>/externalsecret.yaml`

```yaml
---
# yaml-language-server: $schema=https://kube-schemas.pages.dev/external-secrets.io/externalsecret_v1.json
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: <app>
spec:
  refreshInterval: 5m
  secretStoreRef:
    kind: ClusterSecretStore
    name: onepassword
  target:
    name: <app>
  dataFrom:
    - extract:
        key: <app>
```

If the app needs templated secret data, mirror patterns from similar existing apps instead of forcing a generic template.

### Step 5: Generate cluster overlay manifests

For each selected cluster, create:

`kubernetes/apps/<cluster>/<namespace>/<app>.yaml`

Template:

```yaml
---
# yaml-language-server: $schema=https://kube-schemas.pages.dev/kustomize.toolkit.fluxcd.io/kustomization_v1.json
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: &app <app>
spec:
  interval: 1h
  path: ./kubernetes/apps/base/<namespace>/<app>
  postBuild:
    substitute:
      APP: *app
      CLUSTER: ${CLUSTER}
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
    namespace: flux-system
  wait: false
```

Only include `components` or `dependsOn` when the app needs them. Follow nearby overlay manifests in the same namespace for exact patterns.

### Step 6: Update overlay kustomizations

For each selected cluster, update:

`kubernetes/apps/<cluster>/<namespace>/kustomization.yaml`

Add:

```yaml
resources:
  - ./<app>.yaml
```

Keep the resource list alphabetized.

### Step 7: Verify

Verify that:

1. The base app directory contains the expected files.
2. Every selected cluster has an overlay app manifest.
3. Every selected cluster overlay `kustomization.yaml` references the new app.
4. The HelmRelease uses the `generic` chart from the shared `thanoslabs` `HelmRepository`, and every reference to a chart-made resource uses its `<release>-<key>` name.
5. No plain-text secrets were introduced.

## Notes

- Do not create a per-app chart source for `generic` apps: the `thanoslabs` `HelmRepository` is shared.
- Prefer minimal scaffolding that matches existing apps in the same namespace.
- If the workload is not a good fit for the `generic` chart, stop and ask the user before continuing.