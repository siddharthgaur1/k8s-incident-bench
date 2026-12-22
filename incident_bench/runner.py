"""Run incidents: deploy, inject, wait for the symptom, diagnose, revert, check recovery."""

import json
import random
import time
from datetime import UTC, datetime

from . import agent, rules
from .faults import CATALOGUE
from .kube import VIEWER, Kube, wait_for
from .taxonomy import UNKNOWN, Diagnosis
from .tools import ReadOnlyTools

SETTLE = 6  # seconds between seeing the symptom and starting the clock


def inject(k, fault):
    for step in fault.inject:
        k.run(*step)
    time.sleep(2)  # let the controllers react, so a control is not judged on stale state
    waited = wait_for(lambda: fault.symptom(k), 150, f"symptom of {fault.type}")
    if fault.type == "none":
        wait_for(k.healthy, 90, "control to be healthy")
    return waited


def revert(k, fault):
    for resource in fault.touched:
        k.restore(resource)
    for name in fault.restart_after_revert:
        k.run("rollout", "restart", f"deployment/{name}")
    return wait_for(k.healthy, 120, "recovery after revert")


def fresh_shop(k):
    """A new namespace per incident, so no events or ReplicaSets survive from the last one."""
    k.destroy()
    k.deploy()
    wait_for(k.healthy, 150, "a healthy shop")


def make_diagnosers(names, client):
    table = {"rules": ("", rules.diagnose),
             "llm": (client.model, lambda tools: agent.diagnose(tools, client))}
    return {n: table[n] for n in names}


def schedule(trials, faults, seed=0):
    """Round by round, so a run that stops early still covers every fault evenly."""
    rng = random.Random(seed)
    for trial in range(trials):
        order = list(faults)
        rng.shuffle(order)
        for name in order:
            variants = CATALOGUE[name]
            yield trial, trial % len(variants), variants[trial % len(variants)]


def bench(out, names, client, trials, faults, budget_minutes, check_revert=True):
    k, deadline = Kube(), time.monotonic() + budget_minutes * 60
    diagnosers = make_diagnosers(names, client)
    longest = 0
    with open(out, "a") as f:
        def write(row):
            f.write(json.dumps(row) + "\n")
            f.flush()

        for trial, variant, fault in schedule(trials, faults):
            began = time.monotonic()
            if began + longest > deadline:
                print("time budget reached, stopping early", flush=True)
                break
            row = {"time": datetime.now(UTC).isoformat(timespec="seconds"),
                   "trial": trial, "variant": variant,
                   "true_type": fault.type, "true_resource": fault.resource}
            try:
                fresh_shop(k)
                row["symptom_seconds"] = round(inject(k, fault), 1)
            except (TimeoutError, RuntimeError) as e:
                # Not an incident, so nobody is scored on it. Recorded, never hidden.
                write({**row, "invalid": str(e)})
                print(f"INVALID {fault.type}/{variant}: {e}", flush=True)
                continue
            time.sleep(SETTLE)
            for name, (model, diagnose) in diagnosers.items():
                start = time.monotonic()
                try:
                    d = diagnose(ReadOnlyTools(VIEWER))
                except Exception as e:  # a crash is a wrong answer, not a lost trial
                    d = Diagnosis(UNKNOWN, error=f"{type(e).__name__}: {e}")
                write({**row, "diagnoser": name, "model": model,
                       "pred_type": d.fault_type, "pred_resource": d.resource,
                       "seconds": round(time.monotonic() - start, 2), "steps": d.steps,
                       "reason": d.reason[:300], "error": d.error, "transcript": d.transcript})
                print(f"{fault.type}/{variant} {fault.resource} | {name}: {d.fault_type} "
                      f"{d.resource} ({d.steps} steps)", flush=True)
            if check_revert:
                try:
                    revert(k, fault)
                except (TimeoutError, RuntimeError) as e:
                    print(f"REVERT FAILED {fault.type}/{variant}: {e}", flush=True)
                    write({**row, "revert_failed": str(e)})
            longest = max(longest, time.monotonic() - began)
    k.destroy()
