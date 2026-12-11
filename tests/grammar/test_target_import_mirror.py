from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.services.target import (
    _CSV_NAME,
    _CSV_ORGANIZATIONS,
    _CSV_POSITIONS,
    _CSV_SEEDS,
    _CSV_TAGS,
    _CSV_TARGET,
    _parse_csv,
)

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/target-import.ts")

COLUMNS = {
    "CSV_TARGET": _CSV_TARGET,
    "CSV_TAGS": _CSV_TAGS,
    "CSV_ORGANIZATIONS": _CSV_ORGANIZATIONS,
    "CSV_NAME": _CSV_NAME,
    "CSV_SEEDS": _CSV_SEEDS,
    "CSV_POSITIONS": _CSV_POSITIONS,
}


def _names(const: str) -> list[str]:
    found = re.search(rf"export const {const} = \[(.*?)\];", MIRROR.read_text(), re.S)
    assert found, f"{const} is missing from the mirror"
    return re.findall(r"'([^']+)'", found.group(1))


@pytest.mark.parametrize("const", COLUMNS)
def test_the_frontend_mirror_names_the_same_columns(const: str):
    assert _names(const) == list(COLUMNS[const])


def test_seeds_are_read_under_a_header_row_alone():
    named = _parse_csv(
        'target_value,tags,seeds\nexample.com,prod,"a.example.com, b.example.com;'
        'c.example.com d.example.com"\nexample.org,,\n',
        10,
    )
    assert [item.target_value for item in named] == ["example.com", "example.org"]
    assert named[0].seeds == [
        "a.example.com",
        "b.example.com",
        "c.example.com",
        "d.example.com",
    ]
    assert named[1].seeds == []

    bare = _parse_csv("example.com,prod,Acme,Example,a.example.com\n", 10)
    assert bare[0].display_name == "Example"
    assert bare[0].seeds == []
