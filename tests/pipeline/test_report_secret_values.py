"""No report module reads a secret value column."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.pipeline

REPORTS = Path(__file__).resolve().parents[2] / "reports"
MODELS = frozenset({"Secret", "SecretSighting"})
VALUE_COLUMNS = frozenset({"value", "context"})


def _reads(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    return [
        f"{path.relative_to(REPORTS.parent)}:{node.lineno} {node.value.id}.{node.attr}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in MODELS
        and node.attr in VALUE_COLUMNS
    ]


def test_no_report_section_reads_a_secret_value():
    found = [hit for path in sorted(REPORTS.rglob("*.py")) for hit in _reads(path)]
    assert not found, "\n  ".join(found)
