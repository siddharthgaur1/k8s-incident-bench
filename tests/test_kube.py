import subprocess

import pytest

from incident_bench.kube import Kube


def test_a_hanging_kubectl_is_a_timeout_error(monkeypatch):
    """The runner records TimeoutError as an invalid trial; anything else ends the run."""
    def hang(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(TimeoutError, match="delete namespace"):
        Kube().run("delete", "namespace")
