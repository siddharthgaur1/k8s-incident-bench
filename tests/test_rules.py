"""Rules on hand-written objects. How they do on real incidents is what the benchmark is for."""

import pytest

from incident_bench import rules
from incident_bench.taxonomy import UNKNOWN


def pod(app, state=None, ready=True, **status):
    c = {"name": app, "state": state or {"running": {}}, "ready": ready, "restartCount": 0}
    return {"metadata": {"name": f"{app}-1-x", "labels": {"app": app},
                         "ownerReferences": [{"name": f"{app}-1"}]},
            "status": {"containerStatuses": [c], **status}}


def deployment(name, cpu="500m", replicas=1):
    c = {"image": "i:1", "resources": {"limits": {"cpu": cpu}}}
    return {"metadata": {"name": name},
            "spec": {"replicas": replicas, "template": {"spec": {"containers": [c]}}}}


class FakeTools:
    calls = 0

    def __init__(self, log="result=ok", **objects):
        self.log = log
        self.objects = {"pods": [pod("web"), pod("prober")],
                        "deployments": [deployment("web"), deployment("prober")], **objects}

    def get_json(self, kind):
        return self.objects.get(kind, [])

    def logs(self, _):
        return self.log


def waiting(reason, message=""):
    return {"waiting": {"reason": reason, "message": message}}


UNSCHEDULABLE = {"conditions": [{"reason": "Unschedulable", "message": "0/1 nodes"}]}


@pytest.mark.parametrize("objects,want", [
    ({}, ("none", "none")),
    ({"pods": [pod("web", waiting("ImagePullBackOff"))]}, ("image_pull", "Deployment/web")),
    ({"pods": [pod("web", waiting("CreateContainerConfigError", 'secret "db" not found'))]},
     ("missing_secret", "Secret/db")),
    ({"pods": [pod("web", {"terminated": {"reason": "OOMKilled"}})]},
     ("oom_killed", "Deployment/web")),
    ({"pods": [pod("web", **UNSCHEDULABLE)]}, ("unschedulable", "Deployment/web")),
    ({"deployments": [deployment("web", replicas=0)]}, ("scaled_to_zero", "Deployment/web")),
    ({"services": [{"metadata": {"name": "web"}, "spec": {"selector": {"app": "wbe"}}}]},
     ("service_selector", "Service/web")),
    ({"pods": [pod("web", ready=False)]}, ("readiness_probe", "Deployment/web")),
    ({"log": "result=slow", "deployments": [deployment("web", cpu="5m")]},
     ("cpu_throttling", "Deployment/web")),
])
def test_signatures(objects, want):
    d = rules.diagnose(FakeTools(**objects))
    assert (d.fault_type, d.resource) == want


def test_symptom_without_a_matching_rule_is_unknown_not_a_guess():
    assert rules.diagnose(FakeTools(log="result=wrong_answer")).fault_type == UNKNOWN
