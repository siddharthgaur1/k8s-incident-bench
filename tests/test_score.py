from pathlib import Path

import pytest

from incident_bench import score
from incident_bench.faults import CATALOGUE
from incident_bench.runner import schedule

ROOT = Path(__file__).resolve().parent.parent


def row(true, pred, true_res="Deployment/a", pred_res="Deployment/a"):
    return {"diagnoser": "rules", "model": "", "true_type": true, "true_resource": true_res,
            "pred_type": pred, "pred_resource": pred_res, "seconds": 1.0, "steps": 2}


def test_wilson_matches_known_values():
    lo, hi = score.wilson(8, 10)
    assert (lo, hi) == pytest.approx((0.4902, 0.9433), abs=1e-3)
    assert score.wilson(5, 5)[1] == 1.0 and score.wilson(5, 5)[0] < 0.6
    assert score.wilson(0, 0) == (0.0, 1.0)


def test_match_is_exact_except_for_case_and_plural_kinds():
    assert score.solved(row("a", "a", "Deployment/x", "deployment/X"))
    assert score.solved(row("a", "a", "Secret/x", "Secrets/x"))
    assert score.solved(row("a", "a", "NetworkPolicy/x", "networkpolicies/x"))
    assert not score.solved(row("a", "a", "Service/x", "Service/xs"))
    assert not score.solved(row("a", "a", "NetworkPolicy/x", "networkpolicies"))
    assert not score.solved(row("a", "a", "Deployment/x", "Deployment/x-7f9c"))
    assert not score.solved(row("a", "b"))


def test_tables_keep_control_invalid_and_wrong_answers_visible():
    text = score.tables([row("oom_killed", "oom_killed"), row("oom_killed", "unknown"),
                         row("none", "bad_config", "none"), row("none", "none", "none", "none"),
                         {"true_type": "x", "invalid": "timeout"}])
    assert "| 1/2 = 50%" in text  # accuracy excludes the control
    assert "1/2 = 50%" in text.splitlines()[2].split("|")[5]  # false alarms: control only
    assert "Wrong answers (2)" in text and "not scored): 1" in text


def test_every_round_covers_every_fault():
    plan = [f.type for _, _, f in schedule(2, list(CATALOGUE))]
    n = len(CATALOGUE)
    assert set(plan[:n]) == set(plan[n:]) == set(CATALOGUE)


def test_readme_table_is_generated_from_committed_results():
    readme = (ROOT / "README.md").read_text()
    assert score.report((ROOT / "results").glob("*.jsonl")) in readme
