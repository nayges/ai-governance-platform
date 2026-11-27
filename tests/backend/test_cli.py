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
