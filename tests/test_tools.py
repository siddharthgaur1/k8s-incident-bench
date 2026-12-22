import pytest

from incident_bench.tools import KINDS, ReadOnlyTools, ToolError, compact


@pytest.fixture
def tools(monkeypatch):
    t = ReadOnlyTools("/nonexistent")
    t.seen = []
    monkeypatch.setattr(t, "_kubectl", lambda *a: t.seen.append(a) or "")
    return t


def test_secrets_are_not_an_allowed_kind(tools):
    assert not any("secret" in k for k in KINDS)
    for call in (tools.list, tools.get_json):
        with pytest.raises(ToolError):
            call("secrets")


@pytest.mark.parametrize("name", ["--kubeconfig=/x", "-w", "a b", "a;b", "", None, "secret/x"])
def test_names_cannot_smuggle_flags_or_kinds(tools, name):
    with pytest.raises(ToolError):
        tools.describe("pod", name)
    with pytest.raises(ToolError):
        tools.logs(name)
    assert tools.seen == []


def test_only_read_verbs_are_ever_issued(tools):
    for kind in KINDS:
        tools.list(kind)
        tools.describe(kind, "x")
    tools.logs("x", previous=True)
    assert {a[0] for a in tools.seen} == {"get", "describe", "logs"}


def test_compact_drops_noise_sections_and_caps_length():
    text = "Name:  x\nTolerations:  a\n             b\nImage:  y\nVolumes:\n  v:\n    c\nEvents:  z"
    assert compact(text, 500) == "Name:  x\nImage:  y\nEvents:  z"
    assert "[cut]" in compact("a" * 1000, 100)
