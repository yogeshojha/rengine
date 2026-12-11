"""Order of release versions, a prerelease below its release."""

from __future__ import annotations

import re

_RELEASE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.]+))?")
_RUN = re.compile(r"\d+|[A-Za-z]+")

ReleaseKey = tuple[int, int, int, int, tuple[tuple[int, int | str], ...]]


def release_key(version: str) -> ReleaseKey | None:
    """Sort key of a release version or tag, None for anything else."""
    found = _RELEASE.fullmatch(version.strip())
    if found is None:
        return None
    major, minor, patch, pre = found.groups()
    runs = tuple(
        (0, int(run)) if run.isdigit() else (1, run.lower())
        for run in _RUN.findall(pre or "")
    )
    return (int(major), int(minor), int(patch), 0 if pre else 1, runs)


def is_stable(key: ReleaseKey) -> bool:
    """False for a prerelease."""
    return key[3] == 1


def bare_version(tag: str) -> str:
    """A tag without its leading v."""
    return tag.strip().removeprefix("v")
