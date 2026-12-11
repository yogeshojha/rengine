from __future__ import annotations

import time
import uuid
from types import SimpleNamespace

import pytest

from shared.definitions.default_engine import VULNERABILITY_STAGE
from shared.definitions.intensity import Transport
from shared.definitions.oast import OastConfig, OastMode
from shared.definitions.scan_surface import BUDGET_NOTE
from shared.definitions.tools import TOOL_NAMES
from shared.definitions.vulnerabilities import Scanner, Severity
from shared.services.scan_surface import SurfaceItem, SurfacePlan
from stages.dast_scan.config import DastScanConfig
from stages.dast_scan.scanners.dalfox import DalfoxScanner, _mark_url, _marker
from stages.vulnerability_scan.scanners.base import Coverage, ScannerContext
from tools.dalfox import DalfoxClient, DalfoxOptions, parse_finding
from tools.dalfox.client import DALFOX_ALIASES, DalfoxRun
from tools.runner.executor import merge_extra_args

pytestmark = pytest.mark.pipeline

_V = {
    "type": "V",
    "type_description": "Vulnerable - act on it",
    "detection_method": "dom-verification",
    "inject_type": "inHTML",
    "method": "GET",
    "data": "https://a.example/search?q=<script>alert(1)</script>",
    "param": "q",
    "payload": "<script>alert(1)</script>",
    "evidence": "DOM verification successful",
    "cwe": "CWE-79",
    "severity": "High",
    "message_id": 606,
    "message_str": "Triggered",
}


def test_a_vulnerable_finding_maps_to_a_dalfox_row():
    finding = parse_finding(_V)
    assert finding is not None
    assert finding.scanner == Scanner.DALFOX.value
    assert finding.severity == Severity.HIGH.value
    assert finding.host == "a.example"
    assert finding.port == 443
    assert finding.cwe_ids == ["CWE-79"]
    assert finding.matcher_name == "inHTML"
    assert not finding.interaction


def test_an_oob_finding_is_proven():
    finding = parse_finding({**_V, "detection_method": "oob"})
    assert finding.interaction == {"dalfox": "oob"}


def test_the_meta_line_and_non_claims_are_skipped():
    assert parse_finding({"findings_count": 2, "total_requests": 10}) is None
    assert parse_finding({"type": "I", "cwe": "CWE-1104"}) is None
    assert parse_finding({}) is None


def test_the_finding_fingerprint_is_stable_and_scanner_scoped():
    a = parse_finding(_V)
    b = parse_finding(dict(_V))
    assert a.fingerprint == b.fingerprint
    assert (
        a.fingerprint
        != parse_finding({**_V, "data": "https://b.example/?q=1"}).fingerprint
    )


def test_the_reflection_probe_marks_every_parameter_value():
    marker = "rxdeadbeef"
    marked = _mark_url("https://a/x?id=1&name=bob", marker)
    assert marked == f"https://a/x?id={marker}&name={marker}"
    assert _mark_url("https://a/x", marker) == "https://a/x"


def test_a_fresh_marker_is_long_and_prefixed():
    assert _marker().startswith("rx")
    assert len(_marker()) >= 8


def _args(**over) -> list[str]:
    return DalfoxClient.args(SimpleNamespace(options=DalfoxOptions(**over)))


def test_the_client_streams_jsonl_and_deduplicates_nothing():
    args = _args()
    assert args[0] == "scan"
    assert args[args.index("--format") + 1] == "jsonl"
    assert args[args.index("--dedup-urls") + 1] == "off"
    assert "--skip-mining" in args
    assert "--skip-discovery" in args


def test_every_claim_type_the_parser_accepts_is_asked_for():
    args = _args()
    asked = set(args[args.index("--only-poc") + 1].split(","))
    assert asked == {"v", "r", "a"}


def test_dalfox_takes_tool_args():
    assert "dalfox" in TOOL_NAMES


def test_a_short_flag_cannot_restate_a_stage_flag():
    assert merge_extra_args(_args(rate=5), ["-r", "9999"], aliases=DALFOX_ALIASES) == []


def test_dalfox_starts_nothing_once_the_stage_budget_is_spent(monkeypatch):
    request = SurfaceItem(id=uuid.uuid4(), class_="request", value="https://a/p?id=1")
    scanner = DalfoxScanner(
        ScannerContext(
            session=None,
            scan_id=uuid.uuid4(),
            target_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            cfg=DastScanConfig(max_minutes=30),
            transport=Transport(
                tool="nuclei", rate=150, threads=25, timeout=10, retries=1
            ),
            resolved=None,
            net=None,
            surface=SurfacePlan(requests=[request]),
            selection=None,
            deadline=time.monotonic(),
        )
    )
    monkeypatch.setattr(DalfoxScanner, "availability", lambda _self: (True, None))

    def probe(_self, _plan):
        pytest.fail("the reflection probe ran")

    monkeypatch.setattr(DalfoxScanner, "_reflecting", probe)
    (row,) = scanner.run().coverage
    assert (row.status, row.error) == ("skipped", BUDGET_NOTE)


def _fuzzed(monkeypatch, *, interactsh: bool) -> Coverage:
    scanner = DalfoxScanner(
        ScannerContext(
            session=None,
            scan_id=uuid.uuid4(),
            target_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            cfg=DastScanConfig(),
            transport=Transport(
                tool="nuclei", rate=150, threads=25, timeout=10, retries=1
            ),
            resolved=SimpleNamespace(
                stage=lambda name: (
                    {"interactsh": interactsh} if name == VULNERABILITY_STAGE else {}
                ),
                follow_redirects=None,
                tool_args=lambda _tool: [],
            ),
            net=SimpleNamespace(proxy_url=None, headers={}),
            surface=SurfacePlan(),
            selection=None,
        )
    )
    scanner._oast = OastConfig(
        mode=OastMode.SELF_HOSTED.value, server="oast.example.com"
    )
    monkeypatch.setattr(DalfoxClient, "__init__", lambda _self, **_kw: None)
    monkeypatch.setattr(DalfoxClient, "scan", lambda _self, *_a, **_kw: DalfoxRun())
    return scanner._fuzz(["https://a.example/p?id=1"], Coverage(group=scanner.label))


def test_dalfox_notes_out_of_band_testing_only_on_a_scan_that_runs_it(monkeypatch):
    on = _fuzzed(monkeypatch, interactsh=True)
    off = _fuzzed(monkeypatch, interactsh=False)

    assert on.error == "dalfox does not do out-of-band testing."
    assert off.error is None
