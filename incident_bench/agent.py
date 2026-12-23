"""LLM on-call agent: a bounded JSON-action loop over any OpenAI-compatible endpoint.

JSON actions rather than native tool calling, so the same loop works with small local models
and with providers whose tool-call support differs.
"""

import json
import os
import time
import urllib.error
import urllib.request

from .taxonomy import FAULT_TYPES, NO_FAULT, UNKNOWN, Diagnosis
from .tools import KINDS, ToolError

SYSTEM = f"""You are the on-call engineer for a small shop running on Kubernetes.
Traffic: prober -> gateway -> model, and gateway -> redis. Each is a Deployment with that name.
The prober is a synthetic user; its log shows what users experience right now.
There may or may not be an incident. Find the single root cause, using read-only tools.

Reply with exactly one JSON object per turn. Available actions:
{{"tool": "list", "kind": "<kind>"}}
{{"tool": "describe", "kind": "<kind>", "name": "<name>"}}
{{"tool": "logs", "pod": "<pod name>", "previous": false}}
{{"tool": "answer", "fault_type": "<type>", "resource": "<Kind>/<name>", "reason": "<short>"}}

Kinds: {", ".join(KINDS)}.

fault_type must be one of:
{chr(10).join(f"- {k}: {v}" for k, v in FAULT_TYPES.items())}

A resource looks like Deployment/web, never a pod name. If there is no incident, answer
fault_type "none" and resource "none". Symptoms often show up far from their cause, so check
the evidence before you answer."""


RATE_LIMIT_RETRIES = 6


class ChatClient:
    def __init__(self, base_url=None, model=None, api_key=None, timeout=300):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL")
                         or "http://localhost:11434/v1").rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL") or "llama3.2:3b"
        self.api_key = api_key or os.environ.get("LLM_API_KEY") or "unused"
        self.timeout = timeout

    def chat(self, messages):
        body = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": 200,
                "response_format": {"type": "json_object"}}
        req = urllib.request.Request(
            self.base_url + "/chat/completions", json.dumps(body).encode(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.load(r)["choices"][0]["message"]["content"] or ""
            except urllib.error.HTTPError as e:
                # A rate limit is not a wrong diagnosis, so it must not count as "no answer".
                if e.code != 429 or attempt == RATE_LIMIT_RETRIES:
                    raise
                try:
                    wait = float(e.headers.get("Retry-After", ""))
                except ValueError:
                    wait = 2 ** (attempt + 1)
                time.sleep(max(0, min(wait, 60)))


def act(tools, action):
    """Run one non-answer action. Raises ToolError with a message the model can use."""
    tool = action.get("tool")
    if tool == "list":
        return tools.list(action.get("kind"))
    if tool == "describe":
        return tools.describe(action.get("kind"), action.get("name"))
    if tool == "logs":
        return tools.logs(action.get("pod"), action.get("previous") is True)
    raise ToolError(f"unknown tool {tool!r}; use list, describe, logs or answer")


def parse(text):
    try:
        action = json.loads(text)
    except ValueError:
        raise ToolError("reply was not valid JSON") from None
    if not isinstance(action, dict):
        raise ToolError("reply must be one JSON object")
    if action.get("tool") == "answer" and str(action.get("fault_type")) not in FAULT_TYPES:
        raise ToolError(f"fault_type must be one of {', '.join(FAULT_TYPES)}")
    return action


def diagnose(tools, client, max_steps=8):
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": "Current pods:\n" + tools.list("pods")}]
    log = []

    def result(fault_type, resource, reason="", error=""):
        return Diagnosis(fault_type, resource, reason, len(log), error, tuple(log))

    for step in range(1, max_steps + 1):
        try:
            reply = client.chat(messages)
        except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
            return result(UNKNOWN, NO_FAULT, error=f"llm call failed: {e}")
        log.append(reply)
        try:
            action = parse(reply)
            if action.get("tool") == "answer":
                return result(action["fault_type"], str(action.get("resource") or NO_FAULT),
                              str(action.get("reason", "")))
            output = act(tools, action)
        except ToolError as e:
            output = f"ERROR: {e}"
        if step == max_steps - 1:
            output += "\n\nThis is your last turn. You must use the answer action now."
        messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": output}]
    return result(UNKNOWN, NO_FAULT, error="no answer within the step limit")
