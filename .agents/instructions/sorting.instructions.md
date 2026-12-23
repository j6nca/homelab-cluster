# Sorting instructions for all yaml files

Whenever asked to sort these files, follow these instructions:

- **Default rule**: All fields and properties should be sorted alphabetically at every level of the YAML structure, regardless of how deeply nested they are, unless a specific override rule is provided below or in other applicable instructions files.
- All yaml files should start with `---` at the top of the document.
- All documents should have a `YAML` LSP schema associated with them, if possible, to enable validation and auto-completion features in editors that support it. This is especially important for Kubernetes-related files, which should use the appropriate Kubernetes schema based on their `apiVersion` and `kind` fields. It should be below the `---` at the top of the document.

## Override rules for Kubernetes related file types

- Whenever they are present on the same level of a YAML structure, these fields should be sorted as follows:
  - `apiVersion`
  - `kind`
  - `metadata`
  - `spec`

- The items within the `metadata` section should be sorted as follows:
  - `name`
  - `namespace`
  - `annotations`
  - `labels`

## HelmRelease rules for the generic chart

This section gives instructions specifically for HelmReleases that are based on our `generic` chart. In this repository, that is identified by `spec.chart.spec.chart: generic` with `sourceRef.name: thanoslabs`. Its values are plain Kubernetes manifests, so most of their ordering follows the Kubernetes rules above.

### Sorting rules
Whenever asked to sort these files, follow these instructions:

- The items within the `spec` section should be sorted as follows:
  - `chart`
  - `interval`
  - `dependsOn`
  - `install`
  - `upgrade`
  - `values`

- Items within the `spec.chart.spec` section should be sorted as follows:
  - `chart`
  - `version`
  - `sourceRef`

- Items within the `spec.values` section should be sorted as follows:
  - `metadata` (if present)
  - All other sibling keys at the `spec.values` level should be sorted alphabetically (e.g., `configmaps`, `deployments`, `persistentVolumeClaims`, `services`)

Note: The resource keys under each kind (e.g. `deployments.app`, `deployments.worker`) are NOT required to be sorted. Each resource is a Kubernetes manifest: `metadata` before `spec`, and the `metadata` order above.

**Important:** The sorting rules apply to the HelmRelease structure itself. Do NOT sort arbitrary YAML content embedded within string fields (e.g., `configmaps.*.data.*` values containing YAML configurations).

### Detailed sorting rules for nested sections

- Items within a pod template `spec` (`deployments.*.spec.template.spec`, and the same in `statefulSets`, `jobs`, ...) should be sorted alphabetically, except the following fields which should come last (and in this order):
  - `initContainers` (if present)
  - `containers` (if present)
  - `volumes` (if present)

- Items within each entry of `containers` and `initContainers` should be sorted as follows:
  - `name`
  - `image`
  - Any other fields should be added next in alphabetical order.

- Items within `resources` sections of containers should be sorted as follows:
  - `requests`
  - `limits`

- Items within a Service's `spec` should be sorted as follows:
  - `type` (if present)
  - Any other fields should be added next in alphabetical order.

### Quick reference

**Before sorting, verify the chart is the generic chart:**
1. Check for `spec.chart.spec.chart: generic` from the `thanoslabs` `HelmRepository`.
2. If not, do not apply these sorting rules.

**Decision tree for sorting HelmRelease fields:**

```
At spec.values level?
  → Yes: metadata first (if present), then alphabetical

Within a container or init container?
  → Yes: name, image, then alphabetical

Within a pod template spec?
  → Yes: alphabetical, then initContainers, containers, volumes last

Resource keys under a kind (deployments.app vs deployments.worker)?
  → Do not sort them; sort the keys within each manifest
```
