from __future__ import annotations

import re
from pathlib import Path

import pytest

from shared.definitions.vulnerabilities import TEMPLATE_SETS

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/vulnerabilities.ts")


def _block(name: str) -> str:
    found = re.search(
        rf"export const {name}[^{{]*\{{(.*?)\n\}}", MIRROR.read_text(), re.S
    )
    assert found, f"{name} is missing from the mirror"
    return found.group(1)


def _keys(block: str) -> set[str]:
    return {
        a or b for a, b in re.findall(r"^\s*(?:'([^']+)'|([A-Za-z_]+)):", block, re.M)
    }


def test_every_check_set_has_an_icon():
    assert _keys(_block("TEMPLATE_SET_ICONS")) == {s.key for s in TEMPLATE_SETS}


def test_every_check_set_label_is_mirrored():
    block = _block("TEMPLATE_SET_LABELS")
    labels = {
        a or b: value
        for a, b, value in re.findall(
            r"^\s*(?:'([^']+)'|([A-Za-z_]+)):\s*'([^']+)'", block, re.M
        )
    }
    assert labels == {s.key: s.label for s in TEMPLATE_SETS}
