"""New checks: a follow-up run that tests a target's web assets with the checks the library gained."""

from __future__ import annotations

RUN_LABEL = "New Nuclei templates"
NEW_CHECKS_KEY = "_new_checks"
TEMPLATES_MARK_KEY = "templates"

FOLLOW_UP_STAGES: tuple[str, ...] = ("http_probe", "vulnerability_scan")
MAX_SEEDS_PER_RUN = 5000
MAX_TEMPLATE_IDS = 2000

TARGET_FLAG_TITLE = "Scan with new Nuclei templates"
TARGET_FLAG_HELP = (
    "Scans web assets from completed full scans when new official templates "
    "are available. Evaluated daily."
)


def run_label(count: int) -> str:
    return f"{RUN_LABEL} · {count}"


__all__ = [
    "FOLLOW_UP_STAGES",
    "MAX_SEEDS_PER_RUN",
    "MAX_TEMPLATE_IDS",
    "NEW_CHECKS_KEY",
    "RUN_LABEL",
    "TARGET_FLAG_HELP",
    "TARGET_FLAG_TITLE",
    "TEMPLATES_MARK_KEY",
    "run_label",
]
