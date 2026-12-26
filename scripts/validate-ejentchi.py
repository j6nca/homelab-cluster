#!/usr/bin/env python3
"""Validate the rendered Ejentchi sidecar trust boundary and private route."""
import pathlib
import re
import sys

import yaml

rendered = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "rendered")


def documents(path):
    return [d for d in yaml.safe_load_all(path.read_text()) if isinstance(d, dict)]


def resource(docs, kind, name):
    return next(d for d in docs if d.get("kind") == kind and d["metadata"]["name"] == name)


helm = documents(rendered / "helm__orca__orca.yaml")
deployment = resource(helm, "Deployment", "orca-app")
template = deployment["spec"]["template"]
pod = template["spec"]
containers = {c["name"]: c for c in pod["containers"]}
collector, web = containers["ejentchi-collector"], containers["ejentchi"]
assert pod["automountServiceAccountToken"] is False
assert pod["securityContext"]["runAsNonRoot"] is True
assert template["metadata"]["annotations"]["kubectl.kubernetes.io/default-container"] == "orca"
assert deployment["spec"]["strategy"]["type"] == "Recreate"
assert deployment["spec"]["replicas"] == 1

assert re.fullmatch(r"ghcr\.io/thanoslabs/ejentchi:\d+\.\d+\.\d+@sha256:[0-9a-f]{64}", collector["image"])
assert collector["image"] == web["image"]
assert collector["command"] == ["node", "collector.mjs"]
assert pod["securityContext"]["runAsUser"] == 1000
assert web["securityContext"]["runAsUser"] == 10001
assert web["securityContext"]["runAsGroup"] == 10001
for container in (collector, web):
    security = container["securityContext"]
    assert security["allowPrivilegeEscalation"] is False
    assert security["readOnlyRootFilesystem"] is True
    assert "ALL" in security["capabilities"]["drop"]
    assert not security.get("privileged", False)
    assert not container.get("envFrom")
    assert all("value" in e and "valueFrom" not in e for e in container["env"])
    assert not container.get("readinessProbe"), "Observation health must not gate readiness"

snapshot = "/run/ejentchi/snapshot.json"
collector_env = {e["name"]: e["value"] for e in collector["env"]}
web_env = {e["name"]: e["value"] for e in web["env"]}
assert collector_env == {"ORCA_PROFILE": "/home/node/.config/orca", "EJENTCHI_SNAPSHOT": snapshot}
assert web_env == {
    "HOST": "0.0.0.0",
    "PORT": "8080",
    "EJENTCHI_MODE": "orca",
    "EJENTCHI_ALLOWED_HOSTS": "ejentchi.j6n.internal",
    "EJENTCHI_SNAPSHOT": snapshot,
}
assert not collector.get("ports"), "Collector has no listening port"
assert collector["volumeMounts"] == [
    {"name": "home", "mountPath": "/home/node/.config/orca", "subPath": ".config/orca", "readOnly": True},
    {"name": "ejentchi-snapshot", "mountPath": "/run/ejentchi"},
]
assert web["volumeMounts"] == [
    {"name": "ejentchi-snapshot", "mountPath": "/run/ejentchi", "readOnly": True},
]
volumes = {v["name"]: v for v in pod["volumes"]}
assert volumes["home"]["persistentVolumeClaim"]["claimName"] == "orca-home"
assert volumes["ejentchi-snapshot"]["emptyDir"]["sizeLimit"] == "4Mi"
assert web["livenessProbe"]["httpGet"] == {"path": "/healthz", "port": "ejentchi"}
assert web["ports"] == [{"name": "ejentchi", "containerPort": 8080}]

service = resource(helm, "Service", "orca-ejentchi")["spec"]
assert service["type"] == "ClusterIP"
assert service["selector"] == {"app.kubernetes.io/name": "orca"}
assert template["metadata"]["labels"]["app.kubernetes.io/name"] == "orca"
assert len(service["ports"]) == 1
assert service["ports"][0]["port"] == 8080
assert service["ports"][0]["targetPort"] == "ejentchi"

resources = documents(rendered / "ks__apps__base__ai__orca__release.yaml")
route = resource(resources, "HTTPRoute", "ejentchi-internal")
assert route["spec"]["parentRefs"] == [{"name": "envoy-internal", "namespace": "network"}]
assert route["spec"]["hostnames"] == ["ejentchi.j6n.internal"]
assert route["spec"]["rules"] == [{"backendRefs": [{"name": "orca-ejentchi", "port": 8080}]}]
annotations = route["metadata"]["annotations"]
assert annotations["gethomepage.dev/href"] == "http://ejentchi.j6n.internal"
assert annotations["gethomepage.dev/pod-selector"] == "app.kubernetes.io/name=orca"
assert yaml.safe_load(annotations["gatus.home-operations.com/endpoint"])["url"] == "http://ejentchi.j6n.internal/healthz"

print("Ejentchi rendered sidecar and private routing configuration OK")
