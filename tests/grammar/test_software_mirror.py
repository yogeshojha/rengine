from __future__ import annotations

import re
from pathlib import Path

import pytest

from shared.definitions.software import RANGE_SOURCE_HELP, RangeSource

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/software.ts")


def _block(name: str) -> str:
    found = re.search(
        rf"export (?:const|enum) {name}[^{{]*\{{(.*?)\n\}}", MIRROR.read_text(), re.S
    )
    assert found, f"{name} is missing from the mirror"
    return found.group(1)


def test_range_sources_mirror():
    values = set(re.findall(r"= '([a-z_]+)'", _block("RangeSource")))
    assert values == {source.value for source in RangeSource}


def test_range_source_help_mirror():
    strings = re.findall(
        r"(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")", _block("RANGE_SOURCE_HELP")
    )
    texts = {a or b for a, b in strings}
    assert set(RANGE_SOURCE_HELP.values()) <= texts
