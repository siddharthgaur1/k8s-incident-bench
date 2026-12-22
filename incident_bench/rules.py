"""Rules baseline: the checks an experienced on-call runs through, most specific first.

Written from the taxonomy and general Kubernetes knowledge, and frozen before it was first
run against the fault catalogue. See "Limitations" in the README.
"""

import re

from .taxonomy import NO_FAULT, UNKNOWN, Diagnosis
from .tools import ToolError


def millicores(cpu):
    return float(cpu[:-1]) if cpu.endswith("m") else float(cpu) * 1000


def matches(selector, labels):
    return all(labels.get(k) == v for k, v in selector.items())


def owner(pod):
    """Deployment name, from the ReplicaSet name minus its hash suffix."""
    return pod["metadata"]["ownerReferences"][0]["name"].rsplit("-", 1)[0]


def container_states(pod):
    for c in pod["status"].get("containerStatuses", []):
        for state in (c.get("state", {}), c.get("lastState", {})):
            for detail in state.values():
                yield detail.get("reason", ""), detail.get("message", "")


def diagnose(tools):
    start = tools.calls

    def found(fault_type, resource, reason):
        return Diagnosis(fault_type, resource, reason, tools.calls - start)

    pods = tools.get_json("pods")
    deployments = {d["metadata"]["name"]: d for d in tools.get_json("deployments")}

    # 1. The kubelet or scheduler already says what is wrong.
    for pod in pods:
        name = f"Deployment/{owner(pod)}"
        for reason, message in container_states(pod):
            if reason in ("ErrImagePull", "ImagePullBackOff", "InvalidImageName"):
                return found("image_pull", name, message)
            if m := re.search(r'secret "([^"]+)" not found', message):
                return found("missing_secret", f"Secret/{m[1]}", message)
            if reason == "OOMKilled":
                return found("oom_killed", name, reason)
        for cond in pod["status"].get("conditions", []):
            if cond.get("reason") == "Unschedulable":
                return found("unschedulable", name, cond["message"])

    # 2. Objects that contradict each other.
    for name, d in deployments.items():
        if d["spec"]["replicas"] == 0:
            return found("scaled_to_zero", f"Deployment/{name}", "0 replicas")
    services = {s["metadata"]["name"]: s for s in tools.get_json("services")}
    labels = [p["metadata"]["labels"] for p in pods]
    for name, s in services.items():
        selector = s["spec"].get("selector")
        if selector and not any(matches(selector, lb) for lb in labels):
            return found("service_selector", f"Service/{name}", f"{selector} matches no pod")
    for policy in tools.get_json("networkpolicies"):
        for rule in policy["spec"].get("ingress", []):
            peers = [p["podSelector"].get("matchLabels", {}) for p in rule.get("from", [])
                     if "podSelector" in p]
            if peers and not any(matches(sel, lb) for sel in peers for lb in labels):
                return found("network_policy", f"NetworkPolicy/{policy['metadata']['name']}",
                             f"allowed peers {peers} match no pod")

    # 3. A container that keeps exiting: does its log name a key from its ConfigMap?
    configmaps = {c["metadata"]["name"]: c.get("data", {}) for c in tools.get_json("configmaps")}
    for pod in pods:
        if any(c["restartCount"] for c in pod["status"].get("containerStatuses", [])):
            try:
                text = tools.logs(pod["metadata"]["name"])
            except ToolError:
                continue
            for name, data in configmaps.items():
                if any(key in text for key in data):
                    return found("bad_config", f"ConfigMap/{name}", text[-200:])

    # 4. An address in a ConfigMap that no Service answers to.
    ports = {(n, p["port"]) for n, s in services.items() for p in s["spec"]["ports"]}
    for name, data in configmaps.items():
        for key, value in data.items():
            m = re.fullmatch(r"(?:\w+://)?([a-z][\w-]*):(\d+)/?", value)
            if m and (m[1], int(m[2])) not in ports:
                return found("bad_config", f"ConfigMap/{name}", f"{key}={value} is not a Service")

    # 5. Running but never ready.
    for pod in pods:
        for c in pod["status"].get("containerStatuses", []):
            if "running" in c["state"] and not c["ready"]:
                return found("readiness_probe", f"Deployment/{owner(pod)}", "running, not ready")

    # 6. Everything is green: ask the synthetic check what users see.
    prober = next(p["metadata"]["name"] for p in pods if owner(p) == "prober")
    results = re.findall(r"result=(\w+)", tools.logs(prober))[-4:]
    if "slow" in results or "error" in results:
        for name, d in deployments.items():
            for c in d["spec"]["template"]["spec"]["containers"]:
                cpu = c["resources"].get("limits", {}).get("cpu")
                if cpu and millicores(cpu) < 50:
                    return found("cpu_throttling", f"Deployment/{name}", f"cpu limit {cpu}")
    if "wrong_answer" in results:
        images = {}
        for rs in tools.get_json("replicasets"):
            image = rs["spec"]["template"]["spec"]["containers"][0]["image"]
            images.setdefault(owner(rs), set()).add(image)
        for name, seen in images.items():
            if len(seen) > 1:
                return found("bad_app_version", f"Deployment/{name}", f"image changed: {seen}")
    if results and set(results) == {"ok"}:
        return found(NO_FAULT, NO_FAULT, "synthetic check is healthy")
    return Diagnosis(UNKNOWN, NO_FAULT, f"no rule matched; synthetic check: {results}",
                     tools.calls - start, "no rule matched")
