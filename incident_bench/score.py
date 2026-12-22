"""Exact-match scoring and the generated results tables."""

import json
import re
from math import sqrt
from pathlib import Path
from statistics import median

from .taxonomy import NO_FAULT, UNKNOWN, same_resource

BEGIN, END = "<!-- results:begin (generated, do not edit) -->", "<!-- results:end -->"


def wilson(k, n, z=1.96):
    """95% Wilson score interval; sane for small n and for 0% or 100%."""
    if n == 0:
        return 0.0, 1.0
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def rate(k, n):
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {k / n:.0%} [{lo:.0%}, {hi:.0%}]"


def type_ok(r):
    return r["pred_type"] == r["true_type"]


def resource_ok(r):
    return same_resource(r["pred_resource"], r["true_resource"])


def solved(r):
    return type_ok(r) and resource_ok(r)


def load(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def tables(rows):
    scored = [r for r in rows if "diagnoser" in r]
    who = sorted({(r["diagnoser"], r["model"]) for r in scored})
    names = {w: f"{w[0]} ({w[1]})" if w[1] else w[0] for w in who}
    by = {w: [r for r in scored if (r["diagnoser"], r["model"]) == w] for w in who}

    out = ["| Diagnoser | Root cause (type and resource) | Fault type | Resource "
           "| False alarms on control | No answer | Median time | Median steps |",
           "|---|---|---|---|---|---|---|---|"]
    for w in who:
        faulty = [r for r in by[w] if r["true_type"] != NO_FAULT]
        control = [r for r in by[w] if r["true_type"] == NO_FAULT]
        alarms = sum(r["pred_type"] not in (NO_FAULT, UNKNOWN) for r in control)
        out.append(
            f"| {names[w]} | {rate(sum(map(solved, faulty)), len(faulty))} "
            f"| {rate(sum(map(type_ok, faulty)), len(faulty))} "
            f"| {rate(sum(map(resource_ok, faulty)), len(faulty))} "
            f"| {rate(alarms, len(control))} | {sum(r['pred_type'] == UNKNOWN for r in by[w])} "
            f"| {median(r['seconds'] for r in by[w]):.1f}s "
            f"| {median(r['steps'] for r in by[w]):g} |")

    out += ["", "Solved per fault type:", "",
            "| Fault | " + " | ".join(names[w] for w in who) + " |", "|---" * (len(who) + 1) + "|"]
    for t in sorted({r["true_type"] for r in scored}, key=lambda t: (t == NO_FAULT, t)):
        cells = []
        for w in who:
            rs = [r for r in by[w] if r["true_type"] == t]
            cells.append(f"{sum(map(solved, rs))}/{len(rs)}")
        out.append(f"| {t if t != NO_FAULT else 'none (control)'} | " + " | ".join(cells) + " |")

    wrong = [r for r in scored if not solved(r)]
    if wrong:
        out += ["", f"Wrong answers ({len(wrong)}):", ""]
        out += [f"- {names[(r['diagnoser'], r['model'])]}: `{r['true_type']}` on "
                f"`{r['true_resource']}` → `{r['pred_type']}` on `{r['pred_resource'][:60]}`"
                for r in wrong]
    invalid = sum("invalid" in r for r in rows)
    unreverted = sum("revert_failed" in r for r in rows)
    out += ["", f"Invalid trials (symptom never appeared, not scored): {invalid}. "
                f"Failed reverts: {unreverted}."]
    return "\n".join(out)


def report(paths):
    """One section per results file: different machines are never pooled."""
    parts, has_llm = [], False
    for p in sorted(paths):
        rows = load(p)
        has_llm |= any(r.get("diagnoser") == "llm" for r in rows)
        parts.append(f"### `results/{Path(p).name}`\n\n{tables(rows)}")
    if not has_llm:
        parts.append("### LLM agent\n\nPending CI run: no LLM result file is committed yet.")
    return "\n\n".join(parts)


def update_readme(readme, text):
    s = Path(readme).read_text()
    block = f"{BEGIN}\n\n{text}\n\n{END}"
    new = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), lambda _: block, s, flags=re.S)
    Path(readme).write_text(new)
