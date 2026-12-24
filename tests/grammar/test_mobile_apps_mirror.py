from __future__ import annotations

import re
from pathlib import Path

import pytest

from shared.definitions.mobile_apps import (
    BUILD_LABELS,
    GRANT_LABELS,
    PLATFORM_LABELS,
    SOURCE_LABELS,
    Build,
    Grant,
    Platform,
    Source,
)
from shared.definitions.routes import TargetTab

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/mobile-apps.ts")


def _enum(name: str) -> set[str]:
    block = re.search(rf"export enum {name} \{{(.*?)\}}", MIRROR.read_text(), re.S)
    assert block, f"{name} is missing from the mirror"
    return set(re.findall(r"'([a-z_]+)'", block.group(1)))


@pytest.mark.parametrize(
    ("name", "enum"),
    [("Platform", Platform), ("Build", Build), ("Grant", Grant), ("Source", Source)],
)
def test_enums_mirror(name, enum):
    assert _enum(name) == {member.value for member in enum}


def test_labels_mirror():
    text = MIRROR.read_text()
    for label in [
        *PLATFORM_LABELS.values(),
        *BUILD_LABELS.values(),
        *GRANT_LABELS.values(),
        *SOURCE_LABELS.values(),
    ]:
        assert f"label: '{label}'" in text, label


def test_tab_mirrors():
    text = MIRROR.read_text()
    assert f"MOBILE_APPS_TAB = '{TargetTab.MOBILE_APPS.value}'" in text
