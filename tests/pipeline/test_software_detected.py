from __future__ import annotations

from types import SimpleNamespace

import pytest
import sqlalchemy as sa

from shared.definitions.software import VersionSource
from shared.definitions.vulnerabilities import (
    DETECTION_SETS,
    TEMPLATE_SET_BY_KEY,
    Scanner,
    Severity,
)
from shared.models.software import NvdCpeMatch, NvdCve
from shared.models.threat_intel import KevEntry
from shared.models.vuln_template import TemplateSelection
from shared.models.vulnerability import Vulnerability
from shared.services import software_match
from shared.services.scan_surface.tiers import is_detection, split
from shared.services.software_match import _cpe_pair, _detected_version
from shared.services.vuln_templates import selection_predicate
from shared.utils.software import version_key

pytestmark = pytest.mark.pipeline

CVE = "CVE-2099-0001"
CPE = "cpe:2.3:a:nextcloud:nextcloud_server:*:*:*:*:*:*:*:*"


def test_the_technologies_set_is_a_detection_set():
    spec = TEMPLATE_SET_BY_KEY["technologies"]
    assert spec.detection
    assert not spec.default
    assert "technologies" in DETECTION_SETS


def test_a_detection_set_lifts_the_severity_gate_for_its_tree_only():
    plain = str(
        selection_predicate(
            TemplateSelection(severities=["high"], template_sets=["cve"])
        ).compile(compile_kwargs={"literal_binds": True})
    )
    assert "http/technologies/%" not in plain

    lifted = str(
        selection_predicate(
            TemplateSelection(
                severities=["high"], template_sets=["cve", "technologies"]
            )
        ).compile(compile_kwargs={"literal_binds": True})
    )
    assert "http/technologies/%" in lifted
    assert "'info'" in lifted


@pytest.mark.parametrize(
    ("cpe", "extra", "pair"),
    [
        (CPE, {}, ("nextcloud", "nextcloud_server")),
        (None, {"vendor": "Grafana", "product": "grafana"}, ("grafana", "grafana")),
        ("cpe:2.3:a:*:*:*:*:*:*:*:*:*:*", {}, None),
        (None, {"product": "grafana"}, None),
        ("not a cpe", {}, None),
    ],
)
def test_the_pair_comes_from_the_cpe_then_the_metadata(cpe, extra, pair):
    assert _cpe_pair(cpe, extra) == pair


@pytest.mark.parametrize(
    ("values", "version"),
    [
        (["34.0.5.1"], "34.0.5.1"),
        (["v2.4.1"], "2.4.1"),
        (["8.4.24-1ubuntu1"], "8.4.24-1ubuntu1"),
        (["34.0.5", "34.0.5"], "34.0.5"),
        (["1.2.3", "4.5.6"], None),
        (["admin@example.com"], None),
        (["7"], None),
        ([], None),
    ],
)
def test_a_detection_reads_one_release_or_none(values, version):
    assert _detected_version(values) == version


async def _corpus(estate) -> None:
    for model in (KevEntry, NvdCpeMatch, NvdCve):
        await estate.session.execute(sa.delete(model).where(model.cve == CVE))
    estate.session.add(NvdCve(cve=CVE, severity="high", cvss_score=8.1))
    estate.session.add(
        NvdCpeMatch(
            cve=CVE,
            vendor="nextcloud",
            product="nextcloud_server",
            version_kind="n",
            start_key=version_key("34.0.0"),
            start_incl=True,
            end_key=version_key("34.0.6"),
            end_incl=False,
        )
    )
    await estate.session.flush()


async def _detection(estate, scan: str, version: str, *, tags: list[str], at) -> None:
    sid = estate.scans[scan]
    estate.session.add(
        Vulnerability(
            project_id=estate.project_id,
            scan_id=sid,
            target_id=await estate._target_of(sid),
            fingerprint=f"nextcloud-detect-{version}-{'-'.join(tags)}",
            template_id="nextcloud-detect",
            template_name="Nextcloud Detect",
            severity=Severity.INFO.value,
            matched_at="https://cloud.example.com/login",
            host="cloud.example.com",
            port=443,
            url="https://cloud.example.com/login",
            tags=tags,
            cpe=CPE,
            extracted_results=[version],
            extra={"vendor": "nextcloud", "product": "nextcloud_server"},
            scanner=Scanner.NUCLEI.value,
            discovered_at=at,
        )
    )
    await estate.session.flush()


async def _match(estate, scan: str):
    sid = estate.scans[scan]
    target_id = await estate._target_of(sid)
    return await estate.session.run_sync(
        lambda s: software_match.match_scan(
            s, scan_id=sid, target_id=target_id, project_id=estate.project_id
        )
    )


async def _rows(estate, scan: str) -> list:
    result = await estate.session.execute(
        sa.text(
            "SELECT cve, host, version, product, version_source FROM software_cves "
            "WHERE scan_id = :scan_id ORDER BY cve"
        ),
        {"scan_id": str(estate.scans[scan])},
    )
    return result.all()


async def test_a_detected_version_is_matched_against_the_corpus(durable_estate, now):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await _detection(estate, "s1", "34.0.5.1", tags=["tech", "nextcloud"], at=now)

    result = await _match(estate, "s1")

    assert result.coverage.findings == 1
    assert [tuple(r) for r in await _rows(estate, "s1")] == [
        (
            CVE,
            "cloud.example.com",
            "34.0.5.1",
            "nextcloud_server",
            VersionSource.FINGERPRINT.value,
        )
    ]


async def test_a_fixed_release_is_not_matched(durable_estate, now):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await _detection(estate, "s1", "34.0.7", tags=["tech"], at=now)

    result = await _match(estate, "s1")

    assert result.coverage.findings == 0
    assert await _rows(estate, "s1") == []


async def test_an_info_finding_without_a_detection_tag_is_ignored(durable_estate, now):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await _detection(estate, "s1", "34.0.5.1", tags=["exposure"], at=now)

    result = await _match(estate, "s1")

    assert result.coverage.findings == 0


def _row(path: str, *, requests: int, tags=("tech", "nextcloud")):
    return SimpleNamespace(
        path=path,
        protocol="http",
        tags=list(tags),
        requests=requests,
        paths=["/", "/login", "/nextcloud/login", "/nextcloud/index.php/login"],
        simple=False,
        needs_oast=False,
    )


def test_cheap_fingerprints_run_early_on_every_origin():
    cheap = _row("http/technologies/nextcloud-detect.yaml", requests=4)
    costly = _row("http/technologies/wordpress-plugins.yaml", requests=40)
    product = _row("http/cves/2099/CVE-2099-0001.yaml", requests=4)
    plan = split([cheap, costly, product])
    assert plan.universal == [cheap]
    assert plan.product == [costly, product]
    assert is_detection(cheap)
    assert not is_detection(product)
