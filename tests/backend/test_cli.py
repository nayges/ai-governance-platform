"""CLI: seed, verify-audit exit codes, export with manifest, metrics, reminders."""
import json

import pytest
from sqlalchemy import text

from app import db
from app.cli import main

pytestmark = pytest.mark.usefixtures("clean_db")


def test_cli_seed_verify_export(tmp_path, capsys):
    assert main(["seed"]) == 0
    assert '"created": true' in capsys.readouterr().out
    assert main(["verify-audit"]) == 0
    out = tmp_path / "audit.jsonl"
    assert main(["export-audit", "--out", str(out)]) == 0
    manifest = json.loads((tmp_path / "audit.jsonl.manifest.json").read_text())
    assert manifest["chain_valid"] and manifest["events"] == len(out.read_text().splitlines())
    assert main(["metrics"]) == 0 and main(["reminders"]) == 0
    capsys.readouterr()
    with db.get_engine().begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_no_update_delete"))
        conn.execute(text("UPDATE audit_events SET actor_id = 'u-mallory' WHERE seq = 10"))
        conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_no_update_delete"))
    assert main(["verify-audit"]) == 1
    assert '"first_invalid_seq": 10' in capsys.readouterr().out


def test_cli_reset_demo_guarded(capsys, monkeypatch):
    assert main(["seed"]) == 0
    assert main(["reset-demo", "--confirm-database", "wrong_db"]) == 1
    assert "refused" in capsys.readouterr().err
    name = db.get_engine().url.database
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "app_mode", "production")
    assert main(["reset-demo", "--confirm-database", name]) == 1
    monkeypatch.setattr(get_settings(), "app_mode", "demo")
    assert main(["reset-demo", "--confirm-database", name]) == 0
    with db.get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM ai_systems")).scalar() == 0


def test_offline_verifier_accepts_export_and_detects_tampering(tmp_path, capsys):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "verify_export", Path(__file__).resolve().parents[2] / "backend" / "scripts" / "verify_export.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert main(["seed"]) == 0
    out = tmp_path / "audit.jsonl"
    assert main(["export-audit", "--out", str(out)]) == 0
    capsys.readouterr()
    assert mod.main([str(out)]) == 0
    assert '"valid": true' in capsys.readouterr().out
    lines = out.read_text().splitlines()
    ev = json.loads(lines[4])
    ev["actor_id"] = "u-mallory"
    lines[4] = json.dumps(ev, sort_keys=True, separators=(",", ":"))
    tampered = tmp_path / "tampered.jsonl"
    tampered.write_text("\n".join(lines) + "\n")
    assert mod.main([str(tampered), "--manifest", str(out) + ".manifest.json"]) == 1
    res = json.loads(capsys.readouterr().out)
    assert res["first_invalid_seq"] == 5
    assert any("SHA-256" in p for p in res["problems"])
    # deleting an event breaks the links too
    gap = tmp_path / "gap.jsonl"
    gap.write_text("\n".join(out.read_text().splitlines()[:3] + out.read_text().splitlines()[4:]) + "\n")
    assert mod.verify(gap.read_text(), None, None)["first_invalid_seq"] == 5
