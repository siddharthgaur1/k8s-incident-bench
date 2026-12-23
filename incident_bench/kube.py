"""Admin access for the harness. Diagnosers never see this class."""

import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "deploy" / "shop.yaml"
ADMIN = ROOT / ".state" / "admin.kubeconfig"
VIEWER = ROOT / ".state" / "viewer.kubeconfig"
NS = "shop"


class Kube:
    def run(self, *args, stdin=None, check=True):
        try:
            p = subprocess.run(["kubectl", "--kubeconfig", str(ADMIN), "-n", NS, *args],
                               input=stdin, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired as e:  # not a TimeoutError, which is what callers catch
            raise TimeoutError(f"kubectl {' '.join(args)}: no answer after {e.timeout:g}s") from e
        if check and p.returncode:
            raise RuntimeError(f"kubectl {' '.join(args)}: {p.stderr.strip()}")
        return p.stdout

    def get(self, kind, selector=""):
        return json.loads(self.run("get", kind, "-l", selector, "-o", "json"))["items"]

    # `create`, not `apply`: apply stores the original object in an annotation, which would
    # let a diagnoser diff its way to the answer.
    def deploy(self):
        self.run("create", "-f", str(MANIFEST))

    def destroy(self):
        self.run("delete", "namespace", NS, "--ignore-not-found", "--wait")

    def restore(self, resource):
        """Put one object back to its state in the manifest."""
        docs = self.run("create", "--dry-run=client", "-o", "json", "-f", str(MANIFEST))
        # kubectl prints one JSON object per document, back to back
        decoder, pos = json.JSONDecoder(), 0
        while pos < len(docs):
            obj, end = decoder.raw_decode(docs, pos)
            pos = end + len(docs[end:]) - len(docs[end:].lstrip())
            for item in obj.get("items", [obj]):
                if f"{item['kind']}/{item['metadata']['name']}".lower() == resource.lower():
                    self.run("replace", "--force", "-f", "-", stdin=json.dumps(item))
                    return
        raise KeyError(resource)

    def probe_results(self, n=4):
        """The last n outcomes the synthetic user saw, e.g. ['ok', 'error']."""
        out = self.run("logs", "deployment/prober", f"--tail={n}", check=False)
        return re.findall(r"result=(\w+)", out)

    def healthy(self):
        ready = all(d["status"].get("readyReplicas", 0) == d["spec"]["replicas"] > 0
                    for d in self.get("deployments"))
        return ready and self.probe_results() == ["ok"] * 4


def wait_for(condition, timeout, what):
    """Poll until condition() is true; returns the seconds waited."""
    start = time.monotonic()
    while not condition():
        if time.monotonic() - start > timeout:
            raise TimeoutError(f"timed out after {timeout}s waiting for {what}")
        time.sleep(1)
    return time.monotonic() - start
