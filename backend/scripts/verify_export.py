#!/usr/bin/env python3
"""Verify an audit export OFFLINE, with the Python standard library only (no app code, no database).

    python backend/scripts/verify_export.py audit.jsonl [--manifest audit.jsonl.manifest.json] [--key HMAC_KEY]

Checks: (1) the file's SHA-256 equals the manifest's export_sha256, (2) the optional HMAC signature,
(3) every event's hash recomputes from its canonical JSON, (4) every prev_hash links to the previous event
(a full export must start at seq 1 from the genesis hash), and (5) the last hash equals chain_head_hash when the
export runs to the end of the chain. Exit code 0 = valid, 1 = invalid.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
from pathlib import Path

GENESIS = "0" * 64
FIELDS = ("seq", "occurred_at", "actor_id", "actor_role", "action", "entity_type", "entity_id", "details", "prev_hash")


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def verify(body: str, manifest: dict | None, key: str | None) -> dict:
    problems: list[str] = []
    digest = hashlib.sha256(body.encode()).hexdigest()
    if manifest:
        if manifest.get("export_sha256") != digest:
            problems.append("file SHA-256 does not match manifest export_sha256")
        if key:
            want = hmac.new(key.encode(), digest.encode(), hashlib.sha256).hexdigest()
            if not manifest.get("signature") or not hmac.compare_digest(want, manifest["signature"]):
                problems.append("HMAC signature missing or invalid")
    events = [json.loads(line) for line in body.splitlines() if line.strip()]
    first_bad = None
    prev = GENESIS if events and events[0]["seq"] == 1 else (events[0]["prev_hash"] if events else GENESIS)
    for i, ev in enumerate(events):
        expected_seq = events[0]["seq"] + i
        reason = None
        if ev["seq"] != expected_seq:
            reason = "sequence gap"
        elif ev["prev_hash"] != prev:
            reason = "prev_hash does not link"
        elif hashlib.sha256(canonical({k: ev[k] for k in FIELDS}).encode()).hexdigest() != ev["hash"]:
            reason = "content hash mismatch"
        if reason:
            first_bad = ev["seq"]
            problems.append(f"seq {ev['seq']}: {reason}")
            break
        prev = ev["hash"]
    if manifest and events and first_bad is None:
        if manifest.get("events") != len(events):
            problems.append("event count differs from manifest")
        if manifest.get("last_seq") == events[-1]["seq"] and manifest.get("chain_head_hash") != events[-1]["hash"] \
                and manifest.get("first_seq") == 1:
            problems.append("last hash does not equal manifest chain_head_hash")
    return {"valid": not problems, "events": len(events), "export_sha256": digest, "first_invalid_seq": first_bad,
            "problems": problems, "head_hash": events[-1]["hash"] if events else GENESIS}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("export")
    p.add_argument("--manifest")
    p.add_argument("--key", help="HMAC key used for AUDIT_EXPORT_SIGNING_KEY (optional)")
    a = p.parse_args(argv)
    body = Path(a.export).read_text(encoding="utf-8")
    mpath = Path(a.manifest) if a.manifest else Path(a.export + ".manifest.json")
    manifest = json.loads(mpath.read_text()) if mpath.exists() else None
    res = verify(body, manifest, a.key)
    res["manifest"] = str(mpath) if manifest else None
    print(json.dumps(res, indent=2))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
