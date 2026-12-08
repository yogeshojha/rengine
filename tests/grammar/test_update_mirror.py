from __future__ import annotations

import re
from pathlib import Path

import pytest

from shared.definitions.updates import UpdateStatus

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/updates.ts")


def test_the_update_statuses_match_the_mirror():
    block = re.search(
        r"export const UpdateStatus = \{(.*?)\} as const", MIRROR.read_text(), re.S
    )
    assert block, "UpdateStatus is missing from the mirror"

    mirrored = dict(re.findall(r"(\w+): '([^']+)'", block.group(1)))

    assert mirrored == {status.name: status.value for status in UpdateStatus}
