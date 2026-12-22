"""The only cluster access a diagnoser gets.

Two independent layers keep it read-only: this allowlist (three kubectl verbs, fixed kinds,
validated names) and RBAC on the kubeconfig's ServiceAccount (deploy/rbac.yaml).
"""

import json
import re
import subprocess

KINDS = {
    "pods": "pod",
    "deployments": "deployment",
    "replicasets": "replicaset",
    "services": "service",
    "endpoints": "endpoints",
    "configmaps": "configmap",
    "networkpolicies": "networkpolicy",
    "events": "event",
    "nodes": "node",
}
NAME = re.compile(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?")
HIDDEN = "kube-root-ca.crt"  # present in every namespace, never relevant

# Sections of `kubectl describe` that are long and never carry the answer.
NOISE = re.compile(
    r"\s*(Namespace|Priority|Service Account|Container ID|Image ID|IPs?|IP Famil.*|Host Ports?|"
    r"Mounts|QoS Class|Tolerations|Volumes|Annotations|Session Affinity|Internal Traffic Policy|"
    r"MinReadySeconds|System Info|Machine ID|Lease|PodCIDRs?|Created on|Start Time):"
)


class ToolError(Exception):
    """A refused or failed call. The message is safe to show to the model."""


def compact(text, limit):
    """Drop noisy `describe` lines (and their indented children), then cap the length."""
    out, skip_indent = [], None
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip())
        if skip_indent is not None and line.strip() and indent > skip_indent:
            continue
        skip_indent = None
        if NOISE.match(line):
            skip_indent = indent
        elif line.strip():
            out.append(re.sub(r" {3,}", "  ", line))
    text = "\n".join(out)
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n...[cut]...\n{text[-half:]}"


class ReadOnlyTools:
    def __init__(self, kubeconfig, limit=2200):
        self.kubeconfig, self.limit, self.calls = str(kubeconfig), limit, 0

    def _kubectl(self, *args):
        self.calls += 1
        p = subprocess.run(
            ["kubectl", "--kubeconfig", self.kubeconfig, *args],
            capture_output=True, text=True, timeout=30,
        )
        if p.returncode:
            raise ToolError(p.stderr.strip()[-400:])
        # The kind cluster's name says "bench": hide it from the diagnosers.
        return p.stdout.replace("incident-bench", "shop-prod")

    @staticmethod
    def _kind(kind):
        kind = str(kind).lower()
        for plural, singular in KINDS.items():
            if kind in (plural, singular):
                return plural
        raise ToolError(f"kind {kind!r} is not allowed; use one of {', '.join(KINDS)}")

    @staticmethod
    def _name(name):
        if not NAME.fullmatch(str(name)):
            raise ToolError(f"invalid name {name!r}")
        return str(name)

    def get_json(self, kind):
        """Structured objects, for the rules baseline."""
        items = json.loads(self._kubectl("get", self._kind(kind), "-o", "json"))["items"]
        return [i for i in items if i["metadata"]["name"] != HIDDEN]

    def list(self, kind):
        """`kubectl get <kind>` as a table, for the LLM. Only warnings, in the case of events."""
        kind = self._kind(kind)
        args = ["get", kind]
        if kind == "events":
            args += ["--sort-by=.lastTimestamp", "--field-selector=type=Warning",
                     "-o=custom-columns=TYPE:.type,REASON:.reason,"
                     "OBJECT:.involvedObject.name,MESSAGE:.message"]
        elif kind in ("deployments", "replicasets", "services"):
            args += ["-o=wide"]
        rows = [r for r in self._kubectl(*args).splitlines() if HIDDEN not in r]
        return compact("\n".join(rows), self.limit) or "(none)"

    def describe(self, kind, name):
        return compact(self._kubectl("describe", self._kind(kind), self._name(name)), self.limit)

    def logs(self, pod, previous=False):
        args = ["logs", self._name(pod), "--tail=12"] + (["--previous"] if previous else [])
        return self._kubectl(*args)[-self.limit:]
