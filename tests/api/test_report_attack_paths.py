from __future__ import annotations

import pytest

from reports.analysis.narratives import _exposed_data
from reports.data.models import Finding, Issue
from shared.definitions.vulnerabilities import Severity

pytestmark = pytest.mark.api


def _issue(name: str, severity: str, *tags: str) -> Issue:
    found = Finding(
        template_id=name,
        name=name,
        severity=severity,
        matched_at="https://app.example.com/metrics",
        host="app.example.com",
    )
    return Issue(
        template_id=name,
        name=name,
        severity=severity,
        tags=list(tags),
        findings=[found],
    )


def test_an_exposure_path_carries_the_severity_of_its_worst_finding():
    metrics = _issue("prometheus-metrics", Severity.MEDIUM.value, "exposure", "debug")
    assert _exposed_data(None, [metrics]).severity == Severity.MEDIUM.value

    backup = _issue("zip-backup-files", Severity.HIGH.value, "backup")
    path = _exposed_data(None, [metrics, backup])
    assert path.severity == Severity.HIGH.value
    assert path.count == 2
