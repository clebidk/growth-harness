from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "synthetic" / "cedar-and-steam"


def load(name: str):
    return json.loads((FIXTURE / name).read_text(encoding="utf-8"))


@pytest.fixture
def brand():
    return load("brand.json")


@pytest.fixture
def prompt_set():
    return load("prompt_set.v1.json")


@pytest.fixture
def config():
    return load("business_config.json")


@pytest.fixture
def facts():
    return load("facts.json")


@pytest.fixture
def fixes():
    return load("fixes.json")
