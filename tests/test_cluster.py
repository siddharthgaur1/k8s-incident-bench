"""Live checks, run with `pytest -m cluster` after deploy/cluster.sh."""

import subprocess

import pytest

from incident_bench.kube import NS, VIEWER, Kube
from incident_bench.runner import fresh_shop
from incident_bench.tools import KINDS, ReadOnlyTools

from .test_faults import GIVEAWAYS

pytestmark = pytest.mark.cluster


@pytest.fixture(scope="module", autouse=True)
def shop():
    k = Kube()
    fresh_shop(k)
    yield k
    k.destroy()


def viewer(*args):
    return subprocess.run(["kubectl", "--kubeconfig", str(VIEWER), "-n", NS, *args],
                          capture_output=True, text=True)


@pytest.mark.parametrize("args", [
    ("delete", "deployment", "model"),
    ("scale", "deployment", "model", "--replicas=0"),
    ("patch", "configmap", "model-config", "-p", '{"data":{"THRESHOLD":"9"}}'),
    ("rollout", "restart", "deployment/model"),
    ("exec", "deploy/model", "--", "true"),
    ("run", "x", "--image=redis:7.4.1-alpine"),
    ("get", "secrets"),
    ("get", "secret", "redis-auth", "-o", "yaml"),
    ("get", "pods", "-n", "kube-system"),
])
def test_rbac_refuses(args):
    p = viewer(*args)
    assert p.returncode != 0 and "forbidden" in p.stderr.lower()


def test_rbac_allows_every_tool():
    tools = ReadOnlyTools(VIEWER)
    for kind in KINDS:
        tools.list(kind)
        tools.get_json(kind)
    pod = tools.get_json("pods")[0]["metadata"]["name"]
    assert tools.logs(pod) is not None and "Containers" in tools.describe("pod", pod)


def test_nothing_visible_names_the_benchmark():
    tools = ReadOnlyTools(VIEWER, limit=10**6)
    for kind in KINDS:
        for text in (tools.list(kind), str(tools.get_json(kind))):
            assert not GIVEAWAYS.search(text), kind
            assert "last-applied-configuration" not in text
