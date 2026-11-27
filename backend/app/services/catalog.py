"""Reference data loaded from sample-data/: questionnaire, risk catalog, control catalog, personas, policies."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..config import get_settings


def data_dir() -> Path:
    p = Path(get_settings().sample_data_dir)
    if not p.is_absolute():
        p = (Path(__file__).resolve().parents[2] / p).resolve()
    return p


@lru_cache
def _load(name: str, base: str) -> dict:
    return json.loads((Path(base) / name).read_text(encoding="utf-8"))


def load(name: str) -> dict:
    return _load(name, str(data_dir()))


def questionnaire() -> dict:
    return load("questionnaire.v1.json")


def risk_templates() -> list[dict]:
    return load("risk_catalog.json")["risks"]


def controls() -> list[dict]:
    return load("controls.json")["controls"]


def personas() -> list[dict]:
    return load("users.json")["users"]


def scenario() -> dict:
    return load("demo_scenario.json")


def clear_cache() -> None:
    _load.cache_clear()
