from __future__ import annotations

import re
from pathlib import Path

import pytest

from shared.definitions.compare import SIGNAL_RANK, ChangeSignal

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/compare.ts")


def _enum_values(text: str, name: str) -> set[str]:
    block = re.search(rf"export enum {name} \{{(.*?)\}}", text, re.S)
    assert block, f"{name} is missing from the mirror"
    return set(re.findall(r"= '([^']+)'", block.group(1)))


def test_the_frontend_mirror_carries_every_signal():
    mirrored = _enum_values(MIRROR.read_text(), "ChangeSignal")
    assert mirrored == {signal.value for signal in ChangeSignal}


def test_every_signal_has_a_rank():
    assert set(SIGNAL_RANK) == {signal.value for signal in ChangeSignal}
