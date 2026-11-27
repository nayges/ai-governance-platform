"""Transparent scoring: every point traceable to an answer; tiers, flags and risk triggers."""
import pytest
from conftest import ANSWERS_HIGH, ANSWERS_LOW

from app.services import scoring


def test_score_is_sum_of_visible_answer_points():
    r = scoring.score(ANSWERS_HIGH)
    assert r["points"] == sum(row["points"] for row in r["rows"]) == 18
    assert r["max_points"] == sum(row["max_points"] for row in r["rows"]) == 44
    assert r["score"] == 40.9 and r["tier"] == "high"          # 100 × 18 / 44 = 40.909… → 40.9 ≥ 40
    assert "100 × 18 ÷ 44 = 40.9" in r["formula"]
    assert sum(c["points"] for c in r["categories"].values()) == 18


@pytest.mark.parametrize("changes,tier", [
    ({}, "low"),
    ({"q_decision": "significant_decision", "q_affected": "customers", "q_personal_data": "personal"}, "medium"),  # 9 → 20.5
    ({"q_decision": "significant_decision", "q_affected": "customers"}, "low"),                                    # 7 → 15.9
])
def test_tier_boundaries(changes, tier):
    assert scoring.score({**ANSWERS_LOW, **changes})["tier"] == tier


def test_unacceptable_flag_overrides_score():
    r = scoring.score({**ANSWERS_LOW, "q_manipulation": "yes"})
    assert r["score"] < 20 and r["tier"] == "unacceptable"
    assert r["flags"] == [{"question": "q_manipulation", "flag": "unacceptable", "answer": "Yes"}]


def test_partial_answers_are_scored_but_not_complete():
    r = scoring.score({"q_decision": "significant_decision"})
    assert r["answered"] == 1 and not r["complete"] and r["question_count"] == 12


@pytest.mark.parametrize("answers,msg", [({"q_nope": "x"}, "Unknown question"), ({"q_decision": "maybe"}, "Invalid answer")])
def test_invalid_answers_rejected(answers, msg):
    with pytest.raises(scoring.ScoringError, match=msg):
        scoring.score(answers)


def test_triggered_risks_explain_their_cause():
    risks = {r["key"]: r for r in scoring.triggered_risks(ANSWERS_HIGH)}
    assert set(risks) == {"R-FAIRNESS", "R-PRIVACY", "R-DRIFT", "R-SCALE"}
    assert risks["R-FAIRNESS"]["triggered_by"][0]["question"] == "q_decision"
    assert scoring.triggered_risks(ANSWERS_LOW) == []
