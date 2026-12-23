"""The agent loop against a real HTTP server that plays a scripted model."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from incident_bench.agent import SYSTEM, ChatClient, diagnose
from incident_bench.taxonomy import FAULT_TYPES, UNKNOWN
from incident_bench.tools import ToolError


class FakeTools:
    def __init__(self):
        self.log = []

    def list(self, kind):
        self.log.append(("list", kind))
        if kind == "secrets":
            raise ToolError("kind 'secrets' is not allowed")
        return "model-abc 0/1 ImagePullBackOff"

    def describe(self, kind, name):
        self.log.append(("describe", kind, name))
        return "Failed to pull image"

    def logs(self, pod, previous=False):
        self.log.append(("logs", pod, previous))
        return "log line"


@pytest.fixture
def llm():
    """Yields run(replies) -> (diagnosis, tools, requests seen by the server)."""
    state = {"replies": [], "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["requests"].append((self.path, body))
            reply = state["replies"].pop(0) if state["replies"] else None
            if reply == "429":
                self.send_response(429)
                self.send_header("Retry-After", "0")
                self.end_headers()
                return
            data = json.dumps({"choices": [{"message": {"content": reply}}]}).encode()
            self.send_response(200 if reply else 500)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def run(replies, **kw):
        state["replies"] = [r if isinstance(r, str) else json.dumps(r) for r in replies]
        tools = FakeTools()
        client = ChatClient(f"http://127.0.0.1:{server.server_port}/v1", "fake", timeout=5)
        return diagnose(tools, client, **kw), tools, state["requests"]

    yield run
    server.shutdown()


ANSWER = {"tool": "answer", "fault_type": "image_pull", "resource": "Deployment/model"}


def test_investigates_then_answers(llm):
    d, tools, requests = llm([{"tool": "describe", "kind": "pod", "name": "model-abc"},
                              {"tool": "logs", "pod": "model-abc", "previous": True}, ANSWER])
    assert (d.fault_type, d.resource, d.steps, d.error) == ("image_pull", "Deployment/model", 3, "")
    assert ("logs", "model-abc", True) in tools.log
    path, last = requests[-1]
    assert path == "/v1/chat/completions"
    assert "log line" in last["messages"][-1]["content"]


def test_mistakes_are_fed_back_to_the_model(llm):
    d, _, requests = llm(["not json", {"tool": "delete"}, {"tool": "list", "kind": "secrets"},
                          {**ANSWER, "fault_type": "gremlins"}, {**ANSWER, "fault_type": ["x"]},
                          ANSWER])
    assert d.fault_type == "image_pull" and d.steps == 6
    errors = [r[1]["messages"][-1]["content"] for r in requests[1:]]
    assert len(errors) == 5 and all(e.startswith("ERROR") for e in errors)


def test_steps_are_bounded_and_the_last_turn_is_announced(llm):
    d, _, requests = llm([{"tool": "list", "kind": "pods"}] * 10, max_steps=4)
    assert len(requests) == 4 and d.steps == 4
    assert d.fault_type == UNKNOWN and "step limit" in d.error
    assert "last turn" in requests[-1][1]["messages"][-1]["content"]


def test_provider_failure_is_no_answer_not_a_crash(llm):
    d, _, _ = llm([])
    assert d.fault_type == UNKNOWN and "llm call failed" in d.error


def test_rate_limit_is_retried_and_costs_no_step(llm):
    d, _, requests = llm(["429", "429", ANSWER])
    assert (d.fault_type, d.steps, len(requests)) == ("image_pull", 1, 3)
    d, _, _ = llm(["429"] * 20)
    assert d.fault_type == UNKNOWN and "429" in d.error


def test_prompt_offers_every_fault_type():
    assert all(f"- {t}:" in SYSTEM for t in FAULT_TYPES)
