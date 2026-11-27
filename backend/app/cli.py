"""Command line: migrate, seed the fictional demo, verify the audit chain, export it, list reminders."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from alembic import command
from alembic.config import Config

from . import db
from .config import get_settings

BACKEND = Path(__file__).resolve().parents[1]


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")


def reset_demo(settings, confirm: str) -> int:
    """TRUNCATE every table. Refused outside demo mode or when the typed database name does not match."""
    from sqlalchemy import text
    from . import models  # noqa: F401
    engine = db.get_engine()
    if settings.app_mode != "demo" or engine.url.database != confirm:
        print(f"refused: reset-demo needs APP_MODE=demo and --confirm-database {engine.url.database}", file=sys.stderr)
        return 1
    names = ", ".join(t.name for t in db.Base.metadata.sorted_tables)
    with engine.begin() as conn:  # TRUNCATE, because the audit table's trigger rejects DELETE
        conn.execute(text(f"TRUNCATE {names} CASCADE"))
    print(f"reset {engine.url.database}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("seed")
    sub.add_parser("verify-audit")
    ex = sub.add_parser("export-audit")
    ex.add_argument("--format", choices=["jsonl", "csv"], default="jsonl")
    ex.add_argument("--out", required=True)
    sub.add_parser("reminders")
    sub.add_parser("metrics")
    rs = sub.add_parser("reset-demo", help="Wipe ALL data (demo mode only). Used by the e2e suite.")
    rs.add_argument("--confirm-database", required=True, help="Must equal the database name in DATABASE_URL")
    args = p.parse_args(argv)
    settings = get_settings()
    if args.cmd == "migrate":
        migrate()
        print("migrated")
        return 0
    migrate()
    if args.cmd == "reset-demo":
        return reset_demo(settings, args.confirm_database)
    from .services import audit, governance, seed
    with db.session_factory()() as s:
        if args.cmd == "seed":
            print(json.dumps(seed.seed_demo(s, settings), default=str))
            return 0
        if args.cmd == "verify-audit":
            res = audit.verify(s)
            print(json.dumps(res, default=str))
            return 0 if res["valid"] else 1
        if args.cmd == "export-audit":
            key = settings.audit_export_signing_key.get_secret_value() if settings.audit_export_signing_key else None
            body, manifest = audit.export(s, args.format, None, None, key)
            Path(args.out).write_text(body, encoding="utf-8")
            Path(args.out + ".manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            print(json.dumps(manifest))
            return 0 if manifest["chain_valid"] else 1
        if args.cmd == "reminders":
            print(json.dumps(governance.reminders(s, settings, date.today()), default=str, indent=2))
            return 0
        if args.cmd == "metrics":
            m = governance.portfolio_metrics(s, settings, date.today())
            print(json.dumps({"as_of": m["as_of"], "systems": m["systems"], "tiers": m["tiers"],
                              "metrics": [{k: x[k] for k in ("key", "value", "numerator", "denominator")} for x in m["metrics"]]},
                             default=str, indent=2))
            return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
