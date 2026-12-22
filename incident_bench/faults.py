"""The fault catalogue.

A Fault is data: the ground truth, the kubectl steps that inject it, and the symptom that
proves it took effect. Revert restores every touched object from the manifest. Each fault
type has up to three variants, and trial i uses variant i % len(variants).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

from .taxonomy import NO_FAULT

REGISTRY = "registry.shop.internal"


# --- inject steps: tuples of kubectl arguments ---------------------------------------------
def patch(resource, body):
    return ("patch", resource, "--type=strategic", "-p", json.dumps(body))


def container(name, **fields):
    """Patch the only container of a Deployment."""
    body = {"spec": {"template": {"spec": {"containers": [{"name": name, **fields}]}}}}
    return patch(f"deployment/{name}", body)


def node_selector(name, **labels):
    body = {"spec": {"template": {"spec": {"nodeSelector": labels}}}}
    return patch(f"deployment/{name}", body)


def scale(name, n):
    return ("scale", f"deployment/{name}", f"--replicas={n}")


def restart(name):
    return ("rollout", "restart", f"deployment/{name}")


def limits(**kw):
    return {"resources": {"limits": kw}}


# --- symptoms: what the harness must observe before it starts the clock --------------------
def pod_reason(app, *reasons):
    """A container of `app` is (or was last) in one of these states."""
    def check(k):
        for pod in k.get("pods", f"app={app}"):
            for c in pod["status"].get("containerStatuses", []):
                for state in (c.get("state", {}), c.get("lastState", {})):
                    if any(s.get("reason") in reasons for s in state.values()):
                        return True
        return False
    return check


def unschedulable(app):
    return lambda k: any(c.get("reason") == "Unschedulable"
                         for p in k.get("pods", f"app={app}")
                         for c in p["status"].get("conditions", []))


def running_not_ready(app):
    return lambda k: any("running" in c["state"] and not c["ready"]
                         for p in k.get("pods", f"app={app}")
                         for c in p["status"].get("containerStatuses", []))


def users_see(*results):
    """The last four synthetic checks all failed in one of these ways."""
    def check(k):
        seen = k.probe_results()
        return len(seen) == 4 and set(seen) <= set(results)
    return check


def some_wrong(k):
    """Wrong answers with every pod green."""
    seen = k.probe_results()
    return "wrong_answer" in seen and "error" not in seen


def all_ready(k):
    """Start-up is over: every Deployment has all its replicas ready."""
    return all(d["status"].get("readyReplicas") == d["spec"]["replicas"]
               for d in k.get("deployments"))


def both(*checks):
    return lambda k: all(c(k) for c in checks)


@dataclass(frozen=True)
class Fault:
    type: str
    resource: str
    inject: tuple
    symptom: Callable
    restart_after_revert: tuple = ()

    @property
    def touched(self):
        """Objects to restore: everything patched, scaled or deleted."""
        return [step[1] for step in self.inject if step[0] != "rollout"]


DOWN = users_see("error")

CATALOGUE = {
    "image_pull": [
        Fault("image_pull", f"Deployment/{name}", (container(name, image=image),),
              both(pod_reason(name, "ErrImagePull", "ImagePullBackOff"), DOWN))
        for name, image in [("model", f"{REGISTRY}/model:1.0.2"),
                            ("gateway", f"{REGISTRY}/gatway:1.0.0"),
                            ("redis", "redis:7.4.1-alpine3")]
    ],
    "oom_killed": [
        Fault("oom_killed", f"Deployment/{name}", (container(name, **limits(memory="32Mi")),),
              both(pod_reason(name, "OOMKilled"), DOWN))
        for name in ("model", "gateway")
    ],
    "service_selector": [
        Fault("service_selector", f"Service/{name}",
              (patch(f"service/{name}", {"spec": {"selector": {"app": label}}}),), DOWN)
        for name, label in [("model", "model-v1"), ("gateway", "gateway-web"),
                            ("redis", "redis-primary")]
    ],
    "bad_config": [
        Fault("bad_config", "ConfigMap/gateway-config",
              (patch("configmap/gateway-config", {"data": {"MODEL_URL": "http://model:8000"}}),
               restart("gateway")), DOWN, ("gateway",)),
        Fault("bad_config", "ConfigMap/model-config",
              (patch("configmap/model-config",
                     {"data": {"MODEL_PATH": "/models/sentiment-v2.json"}}),
               restart("model")), both(pod_reason("model", "Error"), DOWN), ("model",)),
        # Nothing crashes: every score is under the threshold, so every label is "negative".
        Fault("bad_config", "ConfigMap/model-config",
              (patch("configmap/model-config", {"data": {"THRESHOLD": "50"}}),
               restart("model")), some_wrong, ("model",)),
    ],
    "missing_secret": [
        Fault("missing_secret", f"Secret/{secret}",
              (("delete", f"secret/{secret}"), restart(name)),
              both(pod_reason(name, "CreateContainerConfigError"), DOWN), (name,))
        for secret, name in [("redis-auth", "gateway"), ("model-license", "model")]
    ],
    "readiness_probe": [
        Fault("readiness_probe", f"Deployment/{name}",
              (container(name, readinessProbe={"httpGet": {"path": path, "port": port}}),),
              both(running_not_ready(name), DOWN))
        for name, path, port in [("model", "/ready", 8080), ("gateway", "/healthz", 8081)]
    ],
    "scaled_to_zero": [
        Fault("scaled_to_zero", f"Deployment/{name}", (scale(name, 0),), DOWN)
        for name in ("redis", "model", "gateway")
    ],
    "network_policy": [
        Fault("network_policy", f"NetworkPolicy/{name}-ingress",
              (("patch", f"networkpolicy/{name}-ingress", "--type=merge", "-p", json.dumps(
                  {"spec": {"ingress": [{"from": [{"podSelector": {"matchLabels": {
                      "app": "api"}}}], "ports": [{"port": port}]}]}})),), DOWN)
        for name, port in [("model", 8080), ("redis", 6379), ("gateway", 8080)]
    ],
    "cpu_throttling": [
        Fault("cpu_throttling", f"Deployment/{name}", (container(name, **limits(cpu="20m")),),
              both(all_ready, users_see("slow", "error")))
        for name in ("model", "gateway")
    ],
    "unschedulable": [
        Fault("unschedulable", f"Deployment/{name}", (step,), both(unschedulable(name), DOWN))
        for name, step in [
            ("model", container("model", resources={"requests": {"cpu": "64"},
                                                    "limits": {"cpu": "64"}})),
            ("gateway", node_selector("gateway", **{"topology.kubernetes.io/zone": "eu-west-1a"})),
            ("redis", container("redis", resources={"requests": {"memory": "900Gi"},
                                                    "limits": {"memory": "900Gi"}})),
        ]
    ],
    "bad_app_version": [
        Fault("bad_app_version", f"Deployment/{name}",
              (container(name, image=f"{REGISTRY}/{name}:1.1.0"),), some_wrong)
        for name in ("model", "gateway")
    ],
    # Controls: nothing at all, and two harmless changes that leave traces a jumpy
    # diagnoser could blame.
    NO_FAULT: [
        Fault(NO_FAULT, NO_FAULT, (), users_see("ok")),
        Fault(NO_FAULT, NO_FAULT, (restart("gateway"),), users_see("ok")),
        Fault(NO_FAULT, NO_FAULT, (scale("model", 2),), users_see("ok")),
    ],
}
