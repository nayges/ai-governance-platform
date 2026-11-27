#!/usr/bin/env python3
"""Reproducible local benchmark. WIPES the target database, so it refuses any database whose name lacks "bench".

    DATABASE_URL=postgresql+psycopg://user@host:port/governance_bench python backend/scripts/benchmark.py [--n 50]

Measures (in-process FastAPI TestClient, so no network hop): demo seed time, p50/p95 latency of read endpoints,
the gate check behind an approval attempt, audit append throughput and full-chain verification time.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("APP_MODE", "demo")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "1000000")
os.environ.setdefault("SAMPLE_DATA_DIR", str(Path(__file__).resolve().parents[2] / "sample-data"))


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50, help="requests per endpoint")
    ap.add_argument("--appends", type=int, default=2000, help="extra audit events to append")
    a = ap.parse_args()
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app import db
    from app.cli import migrate
    from app.main import app
    from app.services.governance import Actor
    from app.services import audit
    import logging
    logging.getLogger("governance.api").setLevel(logging.WARNING)

    name = db.get_engine().url.database or ""
    if "bench" not in name:
        print(f"refusing: database '{name}' does not contain 'bench' (this script wipes it)", file=sys.stderr)
        return 2
    migrate()
    from app import models  # noqa: F401
    tables = ", ".join(t.name for t in db.Base.metadata.sorted_tables)
    with db.get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))

    c = TestClient(app)
    c.__enter__()  # run the lifespan (syncs the persona/user directory)
    H = {"X-Demo-User": "u-avery"}
    t0 = time.perf_counter()
    r = c.post("/api/demo/seed", headers=H, json={})
    seed_s = time.perf_counter() - t0
    assert r.status_code == 200, r.text
    systems = c.get("/api/systems", headers=H).json()
    sys_id = {s["ref"]: s["id"] for s in systems}
    reviews = c.get("/api/reviews?status=requested", headers={"X-Demo-User": "u-sofia"}).json()
    blocked = next(rv["id"] for rv in reviews if rv["system"]["ref"] == "SYS-002")

    def timed(method: str, path: str, user: str = "u-avery", body=None, expect=200) -> dict:
        lat = []
        for _ in range(a.n):
            s = time.perf_counter()
            resp = c.request(method, path, headers={"X-Demo-User": user}, json=body)
            lat.append((time.perf_counter() - s) * 1000)
            assert resp.status_code == expect, (path, resp.status_code, resp.text[:200])
        return {"p50_ms": round(statistics.median(lat), 1), "p95_ms": round(pct(lat, 95), 1), "n": a.n}

    endpoints = {
        "GET /api/dashboard (15 systems, all metrics)": timed("GET", "/api/dashboard"),
        "GET /api/systems": timed("GET", "/api/systems"),
        "GET /api/systems/{SYS-002} (detail + gates)": timed("GET", f"/api/systems/{sys_id['SYS-002']}"),
        "POST /api/assessments/preview": timed("POST", "/api/assessments/preview", body={"answers": {"q_decision": "significant_decision"}}),
        "POST approve, blocked by gates (409, rolled back)": timed("POST", f"/api/reviews/{blocked}/approve", "u-sofia", {"note": None}, 409),
        "GET /api/audit/events?limit=200": timed("GET", "/api/audit/events?limit=200"),
    }
    actor = Actor("u-avery", "Avery Chen", "admin")
    Session = db.session_factory()
    t0 = time.perf_counter()
    with Session() as s:
        for i in range(a.appends):
            audit.record(s, actor, "benchmark.event", "benchmark", str(i), {"i": i})
            if i % 100 == 99:
                s.commit()
        s.commit()
    append_s = time.perf_counter() - t0
    with Session() as s:
        t0 = time.perf_counter()
        v = audit.verify(s)
        verify_s = time.perf_counter() - t0
    assert v["valid"]
    out = {
        "environment": {"python": platform.python_version(), "machine": platform.machine(), "db": "local PostgreSQL",
                        "client": "in-process TestClient (no network)"},
        "seed_seconds": round(seed_s, 2),
        "endpoints": endpoints,
        "audit_append": {"events": a.appends, "seconds": round(append_s, 2), "events_per_s": round(a.appends / append_s),
                         "note": "one advisory-locked append each, committed every 100"},
        "audit_verify": {"events": v["events"], "seconds": round(verify_s, 3), "events_per_s": round(v["events"] / verify_s)},
    }
    c.__exit__(None, None, None)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
