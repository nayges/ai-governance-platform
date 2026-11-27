"""Transparent risk scoring: every point in the score is traceable to one answer."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from . import catalog


class ScoringError(ValueError):
    pass


def validate_answers(answers: dict[str, str], q: dict | None = None) -> None:
    q = q or catalog.questionnaire()
    by_id = {x["id"]: x for x in q["questions"]}
    for qid, value in answers.items():
        if qid not in by_id:
            raise ScoringError(f"Unknown question '{qid}'")
        if value not in {o["value"] for o in by_id[qid]["options"]}:
            raise ScoringError(f"Invalid answer '{value}' for question '{qid}'")


def score(answers: dict[str, str], q: dict | None = None) -> dict:
    """Score a (possibly partial) answer set. Score and tier are only final when every question is answered."""
    q = q or catalog.questionnaire()
    validate_answers(answers, q)
    rows, total, maximum, flags, categories = [], 0, 0, [], {}
    for question in q["questions"]:
        opt_max = max(o["points"] for o in question["options"])
        maximum += opt_max
        cat = categories.setdefault(question["category"], {"points": 0, "max": 0})
        cat["max"] += opt_max
        value = answers.get(question["id"])
        opt = next((o for o in question["options"] if o["value"] == value), None)
        pts = opt["points"] if opt else 0
        total += pts
        cat["points"] += pts
        if opt and opt.get("flag"):
            flags.append({"question": question["id"], "flag": opt["flag"], "answer": opt["label"]})
        rows.append({"question": question["id"], "text": question["text"], "category": question["category"],
                     "answer": value, "answer_label": opt["label"] if opt else None, "points": pts, "max_points": opt_max})
    pct = (Decimal(100) * total / maximum).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    th = q["tier_thresholds"]
    if flags:
        tier = "unacceptable"
    elif pct >= th["high"]:
        tier = "high"
    elif pct >= th["medium"]:
        tier = "medium"
    else:
        tier = "low"
    answered = sum(1 for r in rows if r["answer"] is not None)
    return {"questionnaire_version": q["version"], "points": total, "max_points": maximum, "score": float(pct),
            "tier": tier, "flags": flags, "answered": answered, "question_count": len(rows),
            "complete": answered == len(rows), "thresholds": th, "categories": categories, "rows": rows,
            "formula": f"score = 100 × {total} ÷ {maximum} = {pct}; tier: high ≥ {th['high']}, medium ≥ {th['medium']}, "
                       "any 'unacceptable' flag overrides"}


def triggered_risks(answers: dict[str, str], q: dict | None = None) -> list[dict]:
    """Risk templates whose conditions hold, with the answers that triggered them."""
    q = q or catalog.questionnaire()
    points = {}
    for question in q["questions"]:
        opt = next((o for o in question["options"] if o["value"] == answers.get(question["id"])), None)
        points[question["id"]] = (opt["points"] if opt else 0, opt["label"] if opt else None)
    out = []
    for t in catalog.risk_templates():
        hits = [{"question": w["question"], "answer": points[w["question"]][1]}
                for w in t["when"] if points[w["question"]][0] >= w["min_points"]]
        if hits:
            out.append({**t, "triggered_by": hits})
    return out
