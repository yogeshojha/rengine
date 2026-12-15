from __future__ import annotations

from types import SimpleNamespace

import pytest
import sqlalchemy as sa

from shared.definitions.software import Caveat, Confidence, VersionSource
from shared.definitions.vulnerabilities import DETECTION_SETS, TEMPLATE_SET_BY_KEY
from shared.models.http_asset import HttpAsset
from shared.models.software import CveRecordRange, NvdCpeMatch, NvdCve
from shared.models.threat_intel import KevEntry
from shared.models.vuln_template import TemplateSelection
from shared.services import software_detections, software_match, vuln_inventory
from shared.services.scan_surface.tiers import is_detection, split
from shared.services.software_detections import (
    Reading,
    display_name,
    fold_readings,
    identity,
    merge_entry,
    read_version,
)
from shared.services.vuln_templates import parse_template, selection_predicate
from shared.utils.software import cpe_pair, stated_pair, version_key
from stages.vulnerability_scan.scanners.nuclei import _detection_ids, _partition
from tools.nuclei.parser import parse_finding

pytestmark = pytest.mark.pipeline

CVE = "CVE-2099-0001"
JIRA_CVE = "CVE-2099-0002"
WIDGET_CVE = "CVE-2099-0003"
CPE = "cpe:2.3:a:nextcloud:nextcloud_server:*:*:*:*:*:*:*:*"
HOST = "cloud.example.com"

TEMPLATE = """
id: nextcloud-detect
info:
  name: Nextcloud Detect
  author: test
  severity: info
  tags: tech,nextcloud
{classification}
http:
  - method: GET
    path:
      - "{{{{BaseURL}}}}/status.php"
    matchers:
      - type: word
        words:
          - "nextcloud"
{extractors}
"""
CLASSIFICATION = f"  classification:\n    cpe: {CPE}\n"
METADATA = "  metadata:\n    vendor: nextcloud\n    product: nextcloud_server\n"
EXTRACTORS = (
    "    extractors:\n      - type: regex\n        group: 1\n"
    '        regex:\n          - \'"versionstring":"([0-9.]+)"\'\n'
)


def _template(classification: str = CLASSIFICATION, extractors: str = EXTRACTORS):
    return parse_template(
        TEMPLATE.format(classification=classification, extractors=extractors)
    )


# ---------- the set and its selection ----------


def test_the_technologies_set_is_a_detection_set_and_off_by_default():
    spec = TEMPLATE_SET_BY_KEY["technologies"]
    assert spec.detection
    assert not spec.default
    assert "technologies" in DETECTION_SETS


def test_the_detection_set_selects_version_reading_fingerprints_alone():
    plain = str(
        selection_predicate(
            TemplateSelection(severities=["high"], template_sets=["cve"])
        ).compile(compile_kwargs={"literal_binds": True})
    )
    assert "http/technologies/%" not in plain
    assert "reads_version" not in plain

    lifted = str(
        selection_predicate(
            TemplateSelection(
                severities=["high"], template_sets=["cve", "technologies"]
            )
        ).compile(compile_kwargs={"literal_binds": True})
    )
    assert "http/technologies/%" in lifted
    assert "reads_version IS true" in lifted


@pytest.mark.parametrize(
    ("classification", "extractors", "reads"),
    [
        (CLASSIFICATION, EXTRACTORS, True),
        (METADATA, EXTRACTORS, True),
        ("", EXTRACTORS, False),
        (CLASSIFICATION, "", False),
    ],
)
def test_a_check_reads_a_version_when_it_extracts_and_names_a_pair(
    classification, extractors, reads
):
    assert _template(classification, extractors).reads_version is reads


# ---------- reading what a check extracted ----------


@pytest.mark.parametrize(
    ("cpe", "pair"),
    [
        (CPE, ("nextcloud", "nextcloud_server")),
        ("cpe:2.3:a:joomla:joomla\\!:*:*:*:*:*:*:*:*", ("joomla", "joomla\\!")),
        ("cpe:2.3:o:cisco:ios:*:*:*:*:*:*:*:*", ("cisco", "ios")),
        ("cpe:2.3:a:*:*:*:*:*:*:*:*:*:*", None),
        ("cpe:2.3:a:nextcloud", None),
        ("not a cpe", None),
        (None, None),
    ],
)
def test_the_pair_a_cpe_names(cpe, pair):
    assert cpe_pair(cpe) == pair


def test_the_pair_falls_back_to_the_metadata():
    assert stated_pair(None, {"vendor": "Grafana", "product": "grafana"}) == (
        "grafana",
        "grafana",
    )
    assert stated_pair("not a cpe", {"product": "grafana"}) is None
    assert stated_pair(CPE, {"vendor": "x", "product": "y"}) == (
        "nextcloud",
        "nextcloud_server",
    )
    assert stated_pair(None, {"vendor": "v" * 300, "product": "p" * 300}) == (
        "v" * 200,
        "p" * 200,
    )


@pytest.mark.parametrize(
    ("value", "reading"),
    [
        ("34.0.5.1", Reading("34.0.5.1")),
        ('"34.0.5.1"', Reading("34.0.5.1")),
        ("v2.4.1", Reading("2.4.1")),
        ("1.0.2k", Reading("1.0.2k")),
        ("2024.1.0", Reading("2024.1.0")),
        ("2.0.0-beta1", Reading("2.0.0-beta1")),
        ("3.1.2.RELEASE", Reading("3.1.2.RELEASE")),
        ("2.0.0.Final", Reading("2.0.0.Final")),
        ("8.4.24-1ubuntu1", Reading("8.4.24", "ubuntu")),
        ("7.4.3+deb10u1", Reading("7.4.3", "debian")),
        ("2.4.57-2.el9", Reading("2.4.57", "rhel")),
        ("7", None),
        ("1700000000", None),
        ("admin@example.com", None),
        ("BAAI/bge-small", None),
        ("1.2.3 (Ubuntu)", None),
        ("", None),
        (None, None),
    ],
)
def test_a_value_reads_as_one_release_or_nothing(value, reading):
    assert read_version(value) == reading


@pytest.mark.parametrize(
    ("versions", "folded"),
    [
        (["34.0.5"], "34.0.5"),
        (["34.0.5", "34.0.5"], "34.0.5"),
        (["6.5", "6.5.5"], "6.5.5"),
        (["6.5.5", "6.5"], "6.5.5"),
        (["6.5", "6.50"], None),
        (["1.2.3", "4.5.6"], None),
        ([], None),
    ],
)
def test_several_readings_fold_to_the_most_precise_or_disagree(versions, folded):
    result = fold_readings(Reading(v) for v in versions)
    assert (result.version if result else None) == folded


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Nextcloud Detect", "Nextcloud"),
        ("Tomcat Detection", "Tomcat"),
        ("Apache ActiveMQ Artemis - Detection", "Apache ActiveMQ Artemis"),
        ("Matrix Homeserver - Version Detection", "Matrix Homeserver"),
        ("Apache HTTP Server End-of-Life - Detect", "Apache HTTP Server"),
        ("InfluxDB Version Information - Detect", "InfluxDB"),
        ("Magento Version Detect", "Magento"),
        ("Vmware Horizon Version Detect", "Vmware Horizon"),
        ("ProjectSend Login Panel - Detect", "ProjectSend"),
        ("Owncloud StatusPage detection", "Owncloud StatusPage"),
        ("Jitsi Meet Page Detect", "Jitsi Meet"),
        ("Roundcube webmail", "Roundcube webmail"),
        ("Detect", "Detect"),
    ],
)
def test_the_product_name_is_read_off_the_check_title(title, name):
    assert display_name(title) == name


def test_an_entry_is_identified_by_the_pair_the_match_files_it_under():
    detected = {
        "name": "Nextcloud",
        "vendor": "nextcloud",
        "product": "nextcloud_server",
    }
    reported = {"name": "Nextcloud", "version": "34.0.5"}
    assert identity(detected) == identity(reported) == ("nextcloud", "nextcloud_server")
    assert identity({"name": "Tomcat", "vendor": "apache", "product": "tomcat"}) == (
        "apache",
        "tomcat",
    )
    assert identity({"name": "Widget", "vendor": "acme", "product": "widget"}) == (
        "acme",
        "widget",
    )
    assert identity({"name": "Unheard Of", "version": "1.0"}) == (None, "unheard_of")


def _entry(version: str, **extra) -> dict:
    return {
        "name": "Nextcloud",
        "version": version,
        "source": VersionSource.CHECK.value,
        "vendor": "nextcloud",
        "product": "nextcloud_server",
        "check": "nextcloud-detect",
        **extra,
    }


def test_a_detection_folds_into_the_software_list():
    reported = {"name": "Nextcloud", "version": "34.0.5", "source": "fingerprint"}
    other = {"name": "PHP", "version": "8.2.1", "source": "banner"}

    assert merge_entry([other, reported], _entry("34.0.5")) is None
    assert merge_entry([other, reported], _entry("34.0")) is None
    assert merge_entry([other, reported], _entry("34.0.5.1")) == [
        other,
        _entry("34.0.5.1"),
    ]
    assert merge_entry([other, reported], _entry("35.0.0")) == [
        other,
        reported,
        _entry("35.0.0"),
    ]
    assert merge_entry([], _entry("34.0.5")) == [_entry("34.0.5")]
    full = [{"name": f"p{i}", "version": "1.0"} for i in range(60)]
    assert merge_entry(full, _entry("34.0.5")) is None


def _check(path: str, template_id: str, severity: str, reads: bool):
    row = _row(path, requests=1)
    row.template_id, row.severity, row.reads_version = template_id, severity, reads
    return row


def test_only_info_fingerprints_that_read_a_version_are_diverted():
    rows = [
        _check(
            "http/technologies/nextcloud-detect.yaml", "nextcloud-detect", "info", True
        ),
        _check(
            "http/technologies/firebase-detect.yaml", "firebase-detect", "low", False
        ),
        _check("http/technologies/casaos-page.yaml", "casaos-page", "info", False),
        _check("http/cves/2099/CVE-2099-0001.yaml", "CVE-2099-0001", "high", True),
    ]
    assert _detection_ids(rows) == {"nextcloud-detect"}


def test_a_batch_splits_into_findings_and_detections():
    finding = SimpleNamespace(template_id="CVE-2099-0001")
    detection = SimpleNamespace(template_id="nextcloud-detect")
    kept, read = _partition([finding, detection, finding], {"nextcloud-detect"})
    assert kept == [finding, finding]
    assert read == [detection]
    assert _partition([finding], set()) == ([finding], [])


# ---------- writing onto the web asset ----------


def _record(
    version_values: list[str],
    *,
    host: str = HOST,
    path: str = "/status.php",
    template_id: str = "nextcloud-detect",
    name: str = "Nextcloud Detect",
    extractor: str | None = "version",
    cpe: str | None = CPE,
    metadata: dict | None = None,
) -> dict:
    info: dict = {"name": name, "severity": "info", "tags": ["tech", "nextcloud"]}
    if cpe:
        info["classification"] = {"cpe": cpe}
    if metadata:
        info["metadata"] = metadata
    record = {
        "template-id": template_id,
        "template": f"http/technologies/{template_id}.yaml",
        "info": info,
        "type": "http",
        "host": f"https://{host}",
        "matched-at": f"https://{host}{path}",
        "url": f"https://{host}{path}",
        "extracted-results": version_values,
        "timestamp": "2026-12-15T10:00:00Z",
    }
    if extractor:
        record["extractor-name"] = extractor
    return record


async def _asset(estate, scan: str, host: str, *, tech: list, software) -> None:
    await estate.session.execute(
        sa.update(HttpAsset)
        .where(HttpAsset.scan_id == estate.scans[scan], HttpAsset.host == host)
        .values(tech=tech, software=software, webserver="nginx/1.18.0")
    )
    await estate.session.flush()


async def _software_of(estate, scan: str, host: str) -> list | None:
    return await estate.session.scalar(
        sa.select(HttpAsset.software).where(
            HttpAsset.scan_id == estate.scans[scan], HttpAsset.host == host
        )
    )


async def _record_all(estate, scan: str, records: list[dict]):
    sid = estate.scans[scan]
    findings = [parse_finding(r) for r in records]

    def run(session):
        index = vuln_inventory.build_index(session, sid)
        return software_detections.record(
            session, scan_id=sid, findings=findings, index=index
        )

    return await estate.session.run_sync(run)


async def test_a_detected_version_lands_on_the_asset_under_its_httpx_name(
    durable_estate, now
):
    estate = durable_estate
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    await _asset(estate, "s1", HOST, tech=["Nextcloud", "PHP"], software=[])

    recorded = await _record_all(estate, "s1", [_record(["34.0.5.1"])])

    assert (recorded.written, recorded.assets) == (1, 1)
    assert await _software_of(estate, "s1", HOST) == [
        {
            "name": "Nextcloud",
            "version": "34.0.5.1",
            "source": VersionSource.CHECK.value,
            "vendor": "nextcloud",
            "product": "nextcloud_server",
            "check": "nextcloud-detect",
        }
    ]

    again = await _record_all(
        estate, "s1", [_record(["34.0.5.1"], path="/index.php/login")]
    )
    assert (again.written, again.assets) == (0, 0)
    assert len(await _software_of(estate, "s1", HOST)) == 1


async def test_a_product_httpx_also_saw_shadows_a_lookalike_reading_the_same_version(
    durable_estate, now
):
    estate = durable_estate
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    await _asset(estate, "s1", HOST, tech=["Nextcloud"], software=[])
    owncloud = {"vendor": "owncloud", "product": "owncloud"}

    recorded = await _record_all(
        estate,
        "s1",
        [
            _record(["34.0.1.2"]),
            _record(
                ["34.0.1.2"],
                template_id="owncloud-status-page",
                name="Owncloud StatusPage detection",
                cpe=None,
                metadata=owncloud,
            ),
            _record(
                ["10.15.0"],
                template_id="owncloud-login-detect",
                name="ownCloud Login - Detect",
                cpe=None,
                metadata=owncloud,
            ),
        ],
    )

    assert (recorded.written, recorded.shadowed) == (2, 1)
    software = await _software_of(estate, "s1", HOST)
    assert [(e["name"], e["version"]) for e in software] == [
        ("Nextcloud", "34.0.1.2"),
        ("ownCloud Login", "10.15.0"),
    ]


async def test_an_unevaluated_asset_gets_its_httpx_components_first(
    durable_estate, now
):
    estate = durable_estate
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    await _asset(estate, "s1", HOST, tech=["Nextcloud"], software=None)

    recorded = await _record_all(
        estate,
        "s1",
        [
            _record(
                ["8.4.24-1ubuntu1"],
                name="PHP Detect",
                cpe=None,
                metadata={"vendor": "php", "product": "php"},
                template_id="php-detect",
            )
        ],
    )

    assert recorded.written == 1
    software = await _software_of(estate, "s1", HOST)
    assert software[0] == {
        "name": "nginx",
        "version": "1.18.0",
        "source": VersionSource.BANNER.value,
        "distro": None,
    }
    assert software[1] == {
        "name": "PHP",
        "version": "8.4.24",
        "source": VersionSource.CHECK.value,
        "vendor": "php",
        "product": "php",
        "check": "php-detect",
        "distro": "ubuntu",
    }


async def test_a_detection_refines_a_coarser_reading_and_disagreement_writes_nothing(
    durable_estate, now
):
    estate = durable_estate
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST, "blog.example.com"], at=now)
    coarse = [{"name": "WordPress", "version": "6.5", "source": "fingerprint"}]
    await _asset(estate, "s1", "blog.example.com", tech=["WordPress"], software=coarse)
    await _asset(estate, "s1", HOST, tech=[], software=[])
    wordpress = {"vendor": "wordpress", "product": "wordpress"}

    recorded = await _record_all(
        estate,
        "s1",
        [
            _record(
                ["6.5.5"],
                host="blog.example.com",
                template_id="wordpress-detect",
                name="WordPress Detect",
                cpe=None,
                metadata=wordpress,
            ),
            _record(["1.2.3"], extractor="version"),
            _record(["4.5.6"], extractor="version", path="/other"),
        ],
    )

    assert (recorded.written, recorded.ambiguous) == (1, 1)
    assert await _software_of(estate, "s1", "blog.example.com") == [
        {
            "name": "WordPress",
            "version": "6.5.5",
            "source": VersionSource.CHECK.value,
            **wordpress,
            "check": "wordpress-detect",
        }
    ]
    assert await _software_of(estate, "s1", HOST) == []


async def test_a_detection_the_scan_has_no_asset_for_is_counted_not_written(
    durable_estate, now
):
    estate = durable_estate
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)

    recorded = await _record_all(
        estate,
        "s1",
        [
            _record(["34.0.5.1"], host="elsewhere.example.com"),
            _record(["34.0.5.1"], cpe=None, template_id="pairless-detect"),
            _record(["not a version"]),
        ],
    )

    assert (recorded.written, recorded.unplaced, recorded.unnamed, recorded.unread) == (
        0,
        1,
        1,
        1,
    )


def test_a_version_named_extractor_wins_over_the_rest():
    out = software_detections.Recorded()
    index = SimpleNamespace(assets_by_host_port={(HOST, 443): "asset"})
    findings = [
        parse_finding(_record(["Nextcloud"], extractor="product")),
        parse_finding(_record(["34.0.5.1"], extractor="version")),
    ]
    entries = software_detections.entries_of(findings, index, out)
    assert [e["version"] for e in entries["asset"]] == ["34.0.5.1"]


# ---------- the match ----------


async def _corpus(estate) -> None:
    for cve in (CVE, JIRA_CVE, WIDGET_CVE):
        for model in (KevEntry, NvdCpeMatch, NvdCve, CveRecordRange):
            await estate.session.execute(sa.delete(model).where(model.cve == cve))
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
    estate.session.add(NvdCve(cve=JIRA_CVE, severity="medium", cvss_score=5.0))
    estate.session.add(
        NvdCpeMatch(
            cve=JIRA_CVE,
            vendor="atlassian",
            product="jira_server",
            version_kind="n",
            end_key=version_key("9.5.0"),
            end_incl=False,
        )
    )
    estate.session.add(
        CveRecordRange(
            cve=WIDGET_CVE,
            vendor="acme",
            product="widget",
            version_kind="n",
            end_key=version_key("2.0.0"),
            end_incl=False,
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
            "SELECT cve, host, name, version, vendor, product, version_source, "
            "version_check, confidence, caveats FROM software_cves "
            "WHERE scan_id = :scan_id ORDER BY cve"
        ),
        {"scan_id": str(estate.scans[scan])},
    )
    return result.all()


async def test_a_detected_version_is_matched_with_the_check_on_the_row(
    durable_estate, now
):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    await _asset(estate, "s1", HOST, tech=["Nextcloud"], software=[_entry("34.0.5.1")])

    result = await _match(estate, "s1")

    assert result.coverage.findings == 1
    assert result.coverage.mapped == 1
    [row] = await _rows(estate, "s1")
    assert (row.cve, row.host, row.name, row.version) == (
        CVE,
        HOST,
        "Nextcloud",
        "34.0.5.1",
    )
    assert (row.vendor, row.product) == ("nextcloud", "nextcloud_server")
    assert (row.version_source, row.version_check) == (
        VersionSource.CHECK.value,
        "nextcloud-detect",
    )
    assert row.caveats == [Caveat.FINGERPRINT.value]
    assert row.confidence == Confidence.MEDIUM.value


async def test_a_fixed_release_is_not_matched(durable_estate, now):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    await _asset(estate, "s1", HOST, tech=[], software=[_entry("34.0.7")])

    result = await _match(estate, "s1")

    assert result.coverage.findings == 0
    assert await _rows(estate, "s1") == []


async def test_a_stale_pair_a_check_names_is_read_on_every_pair_the_map_knows(
    durable_estate, now
):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    jira = {
        "name": "Jira",
        "version": "9.4.0",
        "source": VersionSource.CHECK.value,
        "vendor": "atlassian",
        "product": "jira",
        "check": "jira-detect",
    }
    await _asset(estate, "s1", HOST, tech=[], software=[jira])

    result = await _match(estate, "s1")

    assert result.coverage.findings == 1
    [row] = await _rows(estate, "s1")
    assert (row.cve, row.vendor, row.product, row.version_check) == (
        JIRA_CVE,
        "atlassian",
        "jira",
        "jira-detect",
    )


async def test_a_pair_the_map_does_not_know_is_matched_when_a_corpus_holds_it(
    durable_estate, now
):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST, "shop.example.com"], at=now)
    widget = {
        "name": "Widget",
        "version": "1.4.0",
        "source": VersionSource.CHECK.value,
        "vendor": "acme",
        "product": "widget",
        "check": "widget-detect",
    }
    gadget = {**widget, "name": "Gadget", "product": "gadget", "check": "gadget-detect"}
    await _asset(estate, "s1", HOST, tech=[], software=[widget])
    await _asset(estate, "s1", "shop.example.com", tech=[], software=[gadget])

    result = await _match(estate, "s1")

    assert result.coverage.findings == 1
    assert (result.coverage.mapped, result.coverage.unmapped) == (1, 1)
    [row] = await _rows(estate, "s1")
    assert (row.cve, row.vendor, row.product, row.name) == (
        WIDGET_CVE,
        "acme",
        "widget",
        "Widget",
    )


async def test_a_package_build_a_check_read_carries_the_backport_caveat(
    durable_estate, now
):
    estate = durable_estate
    await _corpus(estate)
    await estate.scan("t", "s1", at=now)
    await estate.assets("s1", [HOST], at=now)
    await _asset(
        estate, "s1", HOST, tech=[], software=[_entry("34.0.5.1", distro="ubuntu")]
    )

    await _match(estate, "s1")

    [row] = await _rows(estate, "s1")
    assert sorted(row.caveats) == sorted(
        [Caveat.BACKPORT.value, Caveat.FINGERPRINT.value]
    )
    assert row.confidence == Confidence.LOW.value


# ---------- where the fingerprints run ----------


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
