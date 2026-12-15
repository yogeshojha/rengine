from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

import pytest
import sqlalchemy as sa

from app.services.software import SoftwareService
from shared.definitions.software import (
    CVE_RECORD_NAMES,
    PRODUCTS,
    RangeSource,
    canonical_pair,
    known_pair,
    record_name,
    record_pair,
)
from shared.models.http_asset import HttpAsset
from shared.models.software import (
    CveRecord,
    CveRecordRange,
    NvdCpeMatch,
    NvdCve,
    SoftwareFilter,
)
from shared.services import software_match
from shared.services.cve_list import (
    Release,
    apply_records,
    deltas_since,
    note_unmapped,
    record_facts,
    record_rows,
)
from shared.utils.software import version_key as K  # noqa: N812

pytestmark = pytest.mark.pipeline


def _record(cve: str, *blocks: dict, state: str = "PUBLISHED") -> dict:
    return {
        "cveMetadata": {"cveId": cve, "state": state},
        "containers": {"cna": {"affected": list(blocks)}},
    }


def _block(vendor: str, product: str, *versions: dict, **extra) -> dict:
    return {"vendor": vendor, "product": product, "versions": list(versions), **extra}


def _cvss(key: str, score: float, severity: str | None = None) -> dict:
    data = {"baseScore": score, "vectorString": f"{key}/AV:N"}
    if severity:
        data["baseSeverity"] = severity
    return {key: data, "format": "CVSS"}


def _scored(record: dict, *metrics: dict, adp: list[dict] | None = None) -> dict:
    record["containers"]["cna"]["metrics"] = list(metrics)
    if adp is not None:
        record["containers"]["adp"] = adp
    return record


def _spans(rows: list) -> list[tuple]:
    return [(r[1], r[2], r[4], r[5], r[6], r[7], r[8]) for r in rows]


def test_a_range_with_a_start_and_an_exclusive_end():
    rows = record_rows(
        _record(
            "CVE-2099-1",
            _block(
                "vercel",
                "next.js",
                {"version": "16.0.0", "lessThan": "16.4.5", "versionType": "semver"},
            ),
        )
    )
    assert _spans(rows) == [
        ("vercel", "next.js", None, K("16.0.0"), True, K("16.4.5"), False)
    ]
    assert rows[0][3] == "n"
    assert rows[0][9] is False


def test_a_zero_start_is_no_start_and_an_inclusive_end_is_kept():
    rows = record_rows(
        _record(
            "CVE-2099-2",
            _block("gitlab", "gitlab", {"version": "0", "lessThanOrEqual": "17.2.1"}),
        )
    )
    assert _spans(rows) == [("gitlab", "gitlab", None, None, False, K("17.2.1"), True)]


def test_a_range_written_as_comparators():
    rows = record_rows(
        _record(
            "CVE-2099-3",
            _block(
                "angular",
                "angular",
                {"version": ">= 21.0.0-next.0, < 21.0.1", "status": "affected"},
                {"version": "< 19.2.16", "status": "affected"},
                {"version": "= 18.0.0", "status": "affected"},
            ),
        )
    )
    assert _spans(rows) == [
        ("angular", "angular", None, K("21.0.0-next.0"), True, K("21.0.1"), False),
        ("angular", "angular", None, None, False, K("19.2.16"), False),
        ("angular", "angular", K("18.0.0"), None, False, None, False),
    ]


def test_fixed_releases_under_affected_by_default_leave_the_gaps_affected():
    rows = record_rows(
        _record(
            "CVE-2099-4",
            _block(
                "Jenkins Project",
                "Jenkins",
                {"version": "2.588", "lessThan": "*", "status": "unaffected"},
                {"version": "2.580.2", "lessThan": "2.580.*", "status": "unaffected"},
                defaultStatus="affected",
            ),
        )
    )
    assert _spans(rows) == [
        ("jenkins", "jenkins", None, None, False, K("2.580.2"), False),
        ("jenkins", "jenkins", None, K("2.581"), True, K("2.588"), False),
    ]


def test_an_affected_entry_wins_over_the_fixed_list():
    rows = record_rows(
        _record(
            "CVE-2099-5",
            _block(
                "axios",
                "axios",
                {"version": "0.31.0", "lessThan": "0.35.0", "status": "affected"},
                {"version": "0.35.0", "status": "unaffected"},
                defaultStatus="unaffected",
            ),
        )
    )
    assert _spans(rows) == [
        ("axios", "axios", None, K("0.31.0"), True, K("0.35.0"), False)
    ]


@pytest.mark.parametrize(
    "block",
    [
        _block(
            "caddyserver",
            "caddy",
            {"version": "abc1234", "lessThan": "def5678", "versionType": "git"},
        ),
        _block("caddyserver", "caddy", defaultStatus="affected"),
        _block("caddyserver", "caddy", {"version": "*", "lessThan": "*"}),
        _block("caddyserver", "caddy", {"version": "1.0", "lessThan": "a30"}),
        _block("caddyserver", "caddy", {"version": "n/a"}),
        _block("nextcloud", "security-advisories", {"version": "< 1.0"}),
        _block(
            "caddyserver",
            "caddy",
            {"version": "2.0", "lessThan": "*", "status": "unaffected"},
            {"version": "1.0 to 1.9", "status": "unaffected"},
            defaultStatus="affected",
        ),
    ],
    ids=[
        "git",
        "every-version",
        "wildcards",
        "mixed-schemes",
        "unstated",
        "unmapped-name",
        "unreadable-fix",
    ],
)
def test_a_block_that_states_no_version_states_nothing(block: dict):
    assert record_rows(_record("CVE-2099-6", block)) == []


def test_a_rejected_record_states_nothing():
    block = _block("gitlab", "gitlab", {"version": "0", "lessThan": "1.0"})
    assert record_rows(_record("CVE-2099-7", block, state="REJECTED")) == []


def test_a_publisher_cpe_names_the_pair():
    rows = record_rows(
        _record(
            "CVE-2099-8",
            _block(
                "someone",
                "something",
                {"version": "0", "lessThan": "17.0"},
                cpes=["cpe:2.3:a:gitlab:gitlab:*:*:*:*:*:*:*:*"],
            ),
            _block(
                "someone",
                "else",
                {"version": "0", "lessThan": "2.0"},
                cpes=["cpe:/a:redhat:keycloak"],
            ),
            _block(
                "someone",
                "further",
                {"version": "0", "lessThan": "8.0"},
                cpes=["cpe:2.3:a:atlassian:confluence_data_center:*:*:*:*:*:*:*:*"],
            ),
        )
    )
    assert [(r[1], r[2]) for r in rows] == [
        ("gitlab", "gitlab"),
        ("redhat", "keycloak"),
        ("atlassian", "confluence"),
    ]


def test_another_pair_nvd_files_a_product_under_reads_as_the_first():
    assert canonical_pair("atlassian", "confluence_server") == (
        "atlassian",
        "confluence",
    )
    assert canonical_pair("synacor", "zimbra_collaboration_suite") == (
        "zimbra",
        "zimbra_collaboration_suite",
    )
    assert canonical_pair("f5", "nginx") == ("f5", "nginx")
    assert canonical_pair("someone", "something") is None
    firsts = {(p.vendor, p.product) for p in PRODUCTS}
    for spec in PRODUCTS:
        for pair in spec.other_pairs:
            assert spec.vendor, spec.key
            assert pair not in firsts, pair
            assert known_pair(*pair)


def test_the_record_states_its_publishers_score():
    record = _scored(
        _record("CVE-2099-9", _block("gitlab", "gitlab", {"version": "1.0"})),
        _cvss("cvssV3_1", 9.8, "CRITICAL"),
    )
    record["cveMetadata"]["datePublished"] = "2026-12-14T21:00:00.000Z"
    record["containers"]["cna"]["descriptions"] = [
        {"lang": "de", "value": "nein"},
        {"lang": "en-US", "value": "A flaw.\x00"},
    ]
    assert record_facts(record) == (
        "CVE-2099-9",
        "critical",
        9.8,
        "cvssV3_1/AV:N",
        "A flaw.",
        datetime(2026, 12, 14, 21, tzinfo=UTC),
    )
    blank = _record("CVE-2099-9", _block("gitlab", "gitlab", {"version": "1.0"}))
    assert record_facts(blank) == ("CVE-2099-9", None, None, None, None, None)
    from_adp = _scored(blank, adp=[{"metrics": [_cvss("cvssV3_1", 7.5, "HIGH")]}])
    assert record_facts(from_adp)[1:3] == ("high", 7.5)
    banded = _scored(blank, _cvss("cvssV2_0", 10.0), _cvss("cvssV3_0", 5.3))
    assert record_facts(banded)[1:3] == ("medium", 5.3)
    assert record_facts(_scored(blank, _cvss("cvssV2_0", 10.0)))[1:3] == ("high", 10.0)
    assert record_facts(_scored(blank, _cvss("cvssV4_0", 9.3)))[1:3] == (
        "critical",
        9.3,
    )


def test_a_distribution_package_block_is_not_an_unmapped_name():
    counted: Counter = Counter()
    record = _record(
        "CVE-2099-10",
        _block("Red Hat", "Red Hat Enterprise Linux 9", packageName="openssl"),
        _block("Nextcloud", "security-advisories"),
        _block("lodash", "lodash-es", packageName="lodash-es"),
    )
    note_unmapped(record, {"CVE-2099-11"}, counted)
    assert not counted
    note_unmapped(record, {"CVE-2099-10"}, counted)
    assert counted == {"nextcloud|security-advisories": 1}


def test_a_distribution_build_drops_its_release_and_keeps_the_stream_name():
    rows = record_rows(
        _record(
            "CVE-2099-9",
            _block(
                "Red Hat",
                "Red Hat build of Keycloak 26.6",
                {"version": "0", "lessThan": "26.6.8-1.el9", "versionType": "rpm"},
            ),
        )
    )
    assert _spans(rows) == [
        ("redhat", "keycloak", None, None, False, K("26.6.8"), False)
    ]


def test_a_leading_v_and_a_wildcard_end_are_read():
    rows = record_rows(
        _record(
            "CVE-2099-10",
            _block("traefik", "traefik", {"version": "v2.1.0", "lessThan": "v2.x"}),
        )
    )
    assert _spans(rows) == [
        ("traefik", "traefik", None, K("2.1.0"), True, K("3"), False)
    ]


def test_the_same_range_twice_is_one_row():
    block = _block("gitlab", "gitlab", {"version": "0", "lessThan": "1.0"})
    assert len(record_rows(_record("CVE-2099-11", block, block))) == 1


def test_a_plugin_tagline_is_cut_from_the_name():
    assert (
        record_name("TablePress \u2013 Tables in WordPress made easy") == "tablepress"
    )
    assert record_pair(
        "TobiasBg", "TablePress \u2013 Tables in WordPress made easy"
    ) == (
        "tablepress",
        "tablepress",
    )
    assert record_pair("tablepress", "something else") is None


def test_every_record_name_maps_to_a_known_pair_under_its_own_key():
    for vendor, product, record_vendor, record_product in CVE_RECORD_NAMES:
        assert known_pair(vendor, product), (vendor, product)
        assert record_name(record_vendor) == record_vendor
        assert record_name(
            record_product.removesuffix(" *")
        ) == record_product.removesuffix(" *")
        assert record_pair(record_vendor, record_product.removesuffix(" *")) == (
            vendor,
            product,
        )


def _release(tag: str, *, bundle: bool = False, delta: bool = True) -> Release:
    return Release(
        tag,
        (f"https://x/{tag}/all.zip.zip", 1) if bundle else None,
        (f"https://x/{tag}/delta.zip", 1) if delta else None,
    )


def test_the_deltas_follow_the_stored_release_oldest_first():
    listed = [
        _release("cve_2026-12-14_1800Z", bundle=True),
        _release("cve_2026-12-14_1700Z"),
        _release("cve_2026-12-14_1600Z"),
    ]
    assert [r.tag for r in deltas_since(listed, "cve_2026-12-14_1600Z")] == [
        "cve_2026-12-14_1700Z",
        "cve_2026-12-14_1800Z",
    ]
    assert deltas_since(listed, "cve_2026-12-14_1800Z") == []
    assert deltas_since(listed, "cve_2026-12-13_0100Z") is None
    assert deltas_since(listed, None) is None
    listed[1] = _release("cve_2026-12-14_1700Z", delta=False)
    assert deltas_since(listed, "cve_2026-12-14_1600Z") is None
    assert listed[0].day == "2026-12-14"


RECORD_ONLY = "CVE-2099-0201"
ANALYSED = "CVE-2099-0202"
NGINX = [{"name": "Nginx", "version": "1.18.0", "source": "banner"}]


def _range(model, cve: str, end: str):
    return model(
        cve=cve,
        vendor="nginx",
        product="nginx",
        version_kind="n",
        end_key=K(end),
        end_incl=False,
    )


async def _rows(estate, scan: str) -> dict[str, str]:
    result = await estate.session.execute(
        sa.text("SELECT cve, range_source FROM software_cves WHERE scan_id = :s"),
        {"s": str(estate.scans[scan])},
    )
    return dict(result.all())


async def _scores(estate, scan: str) -> dict[str, tuple]:
    result = await estate.session.execute(
        sa.text(
            "SELECT cve, severity, cvss_score, vendor, product "
            "FROM software_cves WHERE scan_id = :s"
        ),
        {"s": str(estate.scans[scan])},
    )
    return {row[0]: tuple(row[1:]) for row in result.all()}


async def _clear_intel(s, *cves: str) -> None:
    named = list(cves or (RECORD_ONLY, ANALYSED))
    for model in (NvdCpeMatch, NvdCve, CveRecordRange, CveRecord):
        await s.execute(sa.delete(model).where(model.cve.in_(named)))
    await s.commit()


async def _match(estate, scan):
    target_id = await estate._target_of(scan)

    def run(session):
        return software_match.match_scan(
            session, scan_id=scan, target_id=target_id, project_id=estate.project_id
        )

    return await estate.session.run_sync(run)


async def test_a_record_range_matches_where_nvd_has_none_and_nvd_wins_elsewhere(
    durable_estate, now
):
    estate = durable_estate
    s = estate.session
    await _clear_intel(s)
    try:
        s.add(CveRecord(cve=RECORD_ONLY, severity="critical", cvss_score=9.8))
        s.add(NvdCve(cve=ANALYSED, severity="high", cvss_score=8.0))
        s.add(CveRecord(cve=ANALYSED, severity="critical", cvss_score=9.8))
        s.add(_range(NvdCpeMatch, ANALYSED, "1.21.0"))
        s.add(_range(CveRecordRange, RECORD_ONLY, "1.21.0"))
        s.add(_range(CveRecordRange, ANALYSED, "1.0.0"))
        await s.flush()
        scan = await estate.scan("t", "s1", at=now)
        await estate.assets("s1", ["www.example.com"], at=now)
        await s.execute(
            sa.update(HttpAsset)
            .where(HttpAsset.scan_id == scan, HttpAsset.host == "www.example.com")
            .values(software=NGINX)
        )
        await s.flush()

        await _match(estate, scan)
        assert await _rows(estate, "s1") == {
            RECORD_ONLY: RangeSource.RECORD.value,
            ANALYSED: RangeSource.NVD.value,
        }
        scores = await _scores(estate, "s1")
        assert scores[RECORD_ONLY][:2] == ("critical", 9.8)
        assert scores[ANALYSED][:2] == ("high", 8.0)

        page = await SoftwareService(s).search(
            scan, SoftwareFilter(q="range:record", limit=50)
        )
        assert page.error is None, page.error
        assert [row.cve for row in page.items] == [RECORD_ONLY]
        assert page.items[0].range_source_label == "CVE record"
        facets = await SoftwareService(s).facets(scan)
        assert {f.key: f.count for f in facets.range} == {"nvd": 1, "record": 1}

        s.add(NvdCve(cve=RECORD_ONLY, severity="high", cvss_score=8.0))
        s.add(_range(NvdCpeMatch, RECORD_ONLY, "1.21.0"))
        await s.flush()
        await _match(estate, scan)
        assert await _rows(estate, "s1") == {
            RECORD_ONLY: RangeSource.NVD.value,
            ANALYSED: RangeSource.NVD.value,
        }
        assert (await _scores(estate, "s1"))[RECORD_ONLY][:2] == ("high", 8.0)
    finally:
        await _clear_intel(s)


MAGENTO_OLD = "CVE-2099-0203"
MAGENTO_BOTH = "CVE-2099-0204"


async def test_a_product_nvd_files_under_several_pairs_is_read_on_each(
    durable_estate, now
):
    estate = durable_estate
    s = estate.session
    await _clear_intel(s, MAGENTO_OLD, MAGENTO_BOTH)

    def match(cve: str, vendor: str) -> NvdCpeMatch:
        return NvdCpeMatch(
            cve=cve,
            vendor=vendor,
            product="magento",
            version_kind="n",
            end_key=K("2.3.1"),
            end_incl=False,
        )

    try:
        s.add(NvdCve(cve=MAGENTO_OLD, severity="high", cvss_score=8.0))
        s.add(NvdCve(cve=MAGENTO_BOTH, severity="medium", cvss_score=5.0))
        s.add(match(MAGENTO_OLD, "magento"))
        s.add(match(MAGENTO_BOTH, "magento"))
        s.add(match(MAGENTO_BOTH, "adobe"))
        await s.flush()
        scan = await estate.scan("t", "s1", at=now)
        await estate.assets("s1", ["shop.example.com"], at=now)
        await s.execute(
            sa.update(HttpAsset)
            .where(HttpAsset.scan_id == scan, HttpAsset.host == "shop.example.com")
            .values(
                software=[{"name": "Magento", "version": "2.3.0", "source": "banner"}]
            )
        )
        await s.flush()
        result = await _match(estate, scan)
        assert (result.coverage.components, result.coverage.mapped) == (1, 1)
        assert await _scores(estate, "s1") == {
            MAGENTO_OLD: ("high", 8.0, "adobe", "magento"),
            MAGENTO_BOTH: ("medium", 5.0, "adobe", "magento"),
        }
    finally:
        await _clear_intel(s, MAGENTO_OLD, MAGENTO_BOTH)


async def test_a_delta_replaces_a_record_and_a_rejection_removes_it(durable_estate):
    estate = durable_estate
    s = estate.session
    await _clear_intel(s)
    block = _block("gitlab", "gitlab", {"version": "0", "lessThan": "1.0"})

    def apply(session, records):
        return apply_records(session, records)

    async def stored() -> tuple[list, str | None]:
        ends = await s.execute(
            sa.select(CveRecordRange.end_key).where(CveRecordRange.cve == RECORD_ONLY)
        )
        return ends.scalars().all(), await s.scalar(
            sa.select(CveRecord.severity).where(CveRecord.cve == RECORD_ONLY)
        )

    try:
        first = _scored(_record(RECORD_ONLY, block), _cvss("cvssV3_1", 7.5, "HIGH"))
        assert await s.run_sync(apply, {RECORD_ONLY: first}) == 1
        assert await stored() == ([K("1.0")], "high")
        later = _block("gitlab", "gitlab", {"version": "0", "lessThan": "2.0"})
        second = _scored(
            _record(RECORD_ONLY, later), _cvss("cvssV3_1", 9.8, "CRITICAL")
        )
        assert await s.run_sync(apply, {RECORD_ONLY: second}) == 1
        assert await stored() == ([K("2.0")], "critical")
        rejected = _record(RECORD_ONLY, later, state="REJECTED")
        assert await s.run_sync(apply, {RECORD_ONLY: rejected}) == 0
        assert await stored() == ([], None)
    finally:
        await _clear_intel(s)
