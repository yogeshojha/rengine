from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from app.services.scan import ScanService
from app.services.scan_compare import (
    SPECS,
    ScanCompareService,
    _columns,
    _rules,
    _side,
)
from shared.definitions.compare import (
    DEFAULT_RANK,
    REFUSAL_REASON,
    ChangeSignal,
    ChangeVerb,
    Comparability,
    Refusal,
)
from shared.definitions.secrets import SecretGroup, SecretState
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import Scanner
from shared.enums.target import TargetType
from shared.models.ip_address import IpAddress
from shared.models.scan import Scan
from shared.models.secret import Secret

pytestmark = pytest.mark.api

WEB = SurfaceDimension.WEB_ASSETS.value
VULNS = SurfaceDimension.VULNERABILITIES.value
SERVICES = SurfaceDimension.SERVICES.value
IPS = SurfaceDimension.IPS.value
SECRETS = SurfaceDimension.SECRETS.value

RAN_WEB = {"subdomain_discovery": "success", "http_probe": "success"}
RAN_VULNS = {"vulnerability_scan": "success"}
RAN_PORTS = {"port_scan": "success"}
RAN_SECRETS = {"secret_mining": "success"}


def _dim(report, key: str):
    return next(d for d in report.dimensions if d.dimension == key)


ENGINE = "Standard"


async def _pair(estate, now, *, config_a=None, config_b=None):
    old = now - timedelta(hours=2)
    a = await estate.scan(
        "example.com", "first", at=old, config=config_a, engine=ENGINE
    )
    b = await estate.scan(
        "example.com", "second", at=now, config=config_b, engine=ENGINE
    )
    return a, b, old


async def test_a_host_present_in_both_runs_is_unchanged(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["a.example.com"], at=old, status=200)
    await estate.hosts("second", ["a.example.com"], at=now, status=200)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    web = _dim(report, WEB)
    assert web.unchanged == 1
    assert web.appeared == 0
    assert web.changed == 0
    assert web.disappeared == 0
    assert report.changes_total == 0
    assert report.headline == "Nothing changed"


async def test_appeared_changed_and_disappeared_are_counted_apart(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["stays.example.com", "goes.example.com"], at=old)
    await estate.hosts("first", ["moves.example.com"], at=old, status=403)
    await estate.hosts("second", ["stays.example.com", "new.example.com"], at=now)
    await estate.hosts("second", ["moves.example.com"], at=now, status=200)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    web = _dim(report, WEB)
    assert web.appeared == 1
    assert web.disappeared == 1
    assert web.changed == 1
    assert web.unchanged == 1


async def test_the_sides_of_the_diff_add_up_to_each_run(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["one.example.com", "two.example.com"], at=old)
    await estate.hosts("second", ["two.example.com", "three.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    web = _dim(report, WEB)
    assert web.disappeared + web.changed + web.unchanged == web.total_baseline
    assert web.appeared + web.changed + web.unchanged == web.total_current


async def test_a_dimension_the_later_run_never_scanned_is_not_covered(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.vulns("first", [("cve-a", "high")], at=old)
    await estate.activity("first", RAN_VULNS)
    await estate.activity("second", {"http_probe": "success"})

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    vulns = _dim(report, VULNS)
    assert vulns.verdict.comparability == Comparability.NOT_COVERED.value
    assert vulns.disappeared == 0, "not scanned is not the same as removed"
    assert vulns.unconfirmed == 0
    assert "Not scanned" in vulns.verdict.note


async def test_a_partial_producing_stage_leaves_missing_rows_unconfirmed(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com"], at=old)
    await estate.hosts("second", ["other.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", {"subdomain_discovery": "partial"})

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    web = _dim(report, WEB)
    assert web.disappeared == 0
    assert web.unconfirmed == 1
    assert web.verdict.confirmed is False
    assert web.verdict.comparability == Comparability.QUALITY_DIFFERS.value
    assert web.verdict.note == (
        "Subdomain discovery was partial in the later run."
        " 1 missing web asset not confirmed."
    )


async def test_a_clean_sibling_stage_does_not_confirm_a_partial_one(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com"], at=old)
    await estate.hosts("second", ["other.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity(
        "second",
        {
            "subdomain_discovery": "partial",
            "netblock_sweep": "success",
            "http_probe": "success",
        },
    )

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    web = _dim(report, WEB)
    assert web.disappeared == 0
    assert web.unconfirmed == 1
    assert web.verdict.comparability == Comparability.QUALITY_DIFFERS.value
    assert web.verdict.note.startswith(
        "Subdomain discovery was partial in the later run."
    )


async def test_an_ip_target_compares_addresses_like_for_like(estate, now):
    tid = await estate.target("10.0.0.5", TargetType.IP)
    config = {"target_type": TargetType.IP.value}
    old = now - timedelta(hours=2)
    a = await estate.scan("10.0.0.5", "first", at=old, config=config, engine=ENGINE)
    b = await estate.scan("10.0.0.5", "second", at=now, config=config, engine=ENGINE)
    for name, scan_id in (("first", a), ("second", b)):
        estate.session.add(
            IpAddress(
                scan_id=scan_id,
                target_id=tid,
                project_id=estate.project_id,
                ip="10.0.0.5",
                source="seed",
            )
        )
        await estate.activity(
            name, {"seed_resolution": "success", "port_scan": "success"}
        )

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    ips = _dim(report, IPS)
    assert ips.unchanged == 1
    assert ips.verdict.confirmed is True
    assert ips.verdict.comparability == Comparability.LIKE_FOR_LIKE.value


async def test_a_rengine_check_alone_does_not_cover_vulnerabilities(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.vulns(
        "first", [("takeover-a", "high")], at=old, scanner=Scanner.RENGINE.value
    )
    await estate.vulns("second", [("cve-a", "critical"), ("cve-b", "high")], at=now)
    await estate.activity("first", RAN_WEB | {"takeover": "success"})
    await estate.activity("second", RAN_WEB | RAN_VULNS)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    vulns = _dim(report, VULNS)
    assert vulns.verdict.comparability == Comparability.NOT_COVERED.value
    assert vulns.verdict.note == "Not scanned in the earlier run."
    assert vulns.appeared == 0
    assert vulns.total_baseline == 1


@pytest.mark.parametrize("superseded_first", [True, False])
async def test_a_resumed_stage_reads_its_rerun_not_the_superseded_row(
    estate, now, superseded_first
):
    a, b, _ = await _pair(estate, now)
    await estate.activity("first", RAN_WEB | RAN_VULNS)
    rows = [{"vulnerability_scan": "skipped"}, RAN_WEB | RAN_VULNS]
    for row in rows if superseded_first else rows[::-1]:
        await estate.activity("second", row)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    verdict = _dim(report, VULNS).verdict
    assert verdict.comparability == Comparability.LIKE_FOR_LIKE.value


async def test_a_partial_stage_with_nothing_missing_states_no_count(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["kept.example.com"], at=old)
    await estate.hosts("second", ["kept.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", {"subdomain_discovery": "partial"})

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    note = _dim(report, WEB).verdict.note
    assert "partial in the later run" in note
    assert "missing" not in note


async def test_a_stage_setting_that_differs_is_named(estate, now):
    a, b, _ = await _pair(
        estate,
        now,
        config_a={"stages": {"vulnerability_scan": {"max_minutes": 0}}},
        config_b={"stages": {"vulnerability_scan": {"max_minutes": 2}}},
    )
    await estate.activity("first", RAN_VULNS)
    await estate.activity("second", RAN_VULNS)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    vulns = _dim(report, VULNS)
    assert vulns.verdict.comparability == Comparability.SETTINGS_DIFFER.value
    assert [s.field for s in vulns.verdict.settings] == ["max_minutes"]
    assert (vulns.verdict.settings[0].before, vulns.verdict.settings[0].after) == (
        "0",
        "2",
    )
    assert report.comparability == Comparability.SETTINGS_DIFFER.value
    assert _dim(report, WEB).verdict.compared is False


async def test_a_reordered_list_setting_is_not_a_difference(estate, now):
    a, b, _ = await _pair(
        estate,
        now,
        config_a={"stages": {"subdomain_discovery": {"sources": ["a", "b"]}}},
        config_b={"stages": {"subdomain_discovery": {"sources": ["b", "a"]}}},
    )
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    assert report.setting_diff == []
    assert _dim(report, WEB).verdict.comparability == Comparability.LIKE_FOR_LIKE.value
    assert report.comparability == Comparability.LIKE_FOR_LIKE.value


async def test_a_reordered_technology_list_is_not_a_change(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["a.example.com"], at=old, tech=["nginx", "php"])
    await estate.hosts("second", ["a.example.com"], at=now, tech=["php", "nginx"])
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    assert _dim(report, WEB).changed == 0


async def test_the_count_is_a_promise(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com", "stays.example.com"], at=old)
    await estate.hosts("second", ["stays.example.com", "new.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    service = ScanCompareService(estate.session)
    report = await service.comparison(a, b, estate.project_id)
    web = _dim(report, WEB)
    rows = await service.rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[],
        page=1,
        size=50,
    )

    listed = web.appeared + web.changed + web.disappeared + web.unconfirmed
    assert rows.total == listed
    assert len(rows.items) == listed


async def test_one_verb_returns_only_its_own_rows(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com"], at=old)
    await estate.hosts("second", ["new.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    rows = await ScanCompareService(estate.session).rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[ChangeVerb.APPEARED.value],
        page=1,
        size=50,
    )

    assert rows.total == 1
    assert rows.items[0].title == "new.example.com"
    assert rows.items[0].verb == ChangeVerb.APPEARED.value


async def test_a_dropped_authentication_outranks_a_new_host(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["locked.example.com"], at=old, status=403)
    await estate.hosts("second", ["locked.example.com"], at=now, status=200)
    await estate.hosts("second", ["new.example.com"], at=now, status=200)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    rows = await ScanCompareService(estate.session).rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[],
        page=1,
        size=50,
    )

    assert [r.signal for r in rows.items] == ["auth_dropped", "host_appeared"]


async def test_a_sensitive_port_opening_is_named(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.ports("first", [("10.0.0.1", 443, "https")], at=old)
    await estate.ports(
        "second", [("10.0.0.1", 443, "https"), ("10.0.0.1", 3306, "mysql")], at=now
    )
    await estate.activity("first", RAN_PORTS)
    await estate.activity("second", RAN_PORTS)

    rows = await ScanCompareService(estate.session).rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=SERVICES,
        verbs=[],
        page=1,
        size=50,
    )

    assert rows.total == 1
    assert rows.items[0].signal == "sensitive_service_opened"
    assert rows.items[0].sensitive is True
    assert rows.items[0].title == "10.0.0.1:3306"


async def _secret(
    estate, scan: str, value: str, *, at: datetime, is_secret: bool = True
) -> None:
    sid = estate.scans[scan]
    state = SecretState.EXPOSED if is_secret else SecretState.PUBLIC
    estate.session.add(
        Secret(
            project_id=estate.project_id,
            scan_id=sid,
            target_id=await estate._target_of(sid),
            fingerprint=value,
            kind="generic",
            group=SecretGroup.AUTH.value,
            state=state.value,
            is_secret=is_secret,
            value=value,
            host="www.example.com",
            url="https://www.example.com/app.js",
            discovered_at=at,
        )
    )
    await estate.session.flush()


async def test_a_public_identifier_that_appears_is_named(estate, now):
    a, b, old = await _pair(estate, now)
    await _secret(estate, "first", "gone", at=old)
    await _secret(estate, "second", "private", at=now)
    await _secret(estate, "second", "public", at=now, is_secret=False)
    await estate.activity("first", RAN_SECRETS)
    await estate.activity("second", RAN_SECRETS)

    rows = await ScanCompareService(estate.session).rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=SECRETS,
        verbs=[],
        page=1,
        size=50,
    )

    assert [(r.title, r.verb, r.signal) for r in rows.items] == [
        ("private", ChangeVerb.APPEARED.value, ChangeSignal.FINDING_APPEARED.value),
        ("public", ChangeVerb.APPEARED.value, ChangeSignal.IDENTIFIER_APPEARED.value),
        ("gone", ChangeVerb.DISAPPEARED.value, ChangeSignal.ASSET_GONE.value),
    ]


def test_no_dimension_leaves_a_row_unranked():
    service = ScanCompareService(None)
    for spec in SPECS.values():
        columns = _columns(spec)
        a = _side(spec, uuid.uuid4(), columns)
        b = _side(spec, uuid.uuid4(), columns)
        _, appeared, gone, both = service._join(spec, a, b)
        ranked = [pred for _, pred in _rules(spec, a, b, appeared, gone, both)]
        for state in (appeared, gone, both):
            assert any(pred is state for pred in ranked), spec.dimension


def test_an_unranked_row_reads_as_a_details_change():
    spec = SPECS[SECRETS]
    columns = _columns(spec)
    row = {"rank": DEFAULT_RANK, "is_appeared": True, "is_gone": False}
    row.update({f"{side}_{name}": None for side in "ab" for name in columns})

    read = ScanCompareService(None)._row(
        spec, row, columns, True, uuid.uuid4(), uuid.uuid4()
    )

    assert read.verb == ChangeVerb.APPEARED.value
    assert read.signal == ChangeSignal.ATTRIBUTES_CHANGED.value


async def test_a_focused_run_is_refused_against_a_full_one(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan("example.com", "census", at=old)
    b = await estate.scan("example.com", "rescan", at=now, scope="focused")

    with pytest.raises(HTTPException) as raised:
        await ScanCompareService(estate.session).comparison(a, b, estate.project_id)

    assert raised.value.status_code == 422
    assert "focused run" in raised.value.detail[0]["msg"]


async def test_a_run_cannot_be_compared_with_itself(estate, now):
    a = await estate.scan("example.com", "only", at=now)

    with pytest.raises(HTTPException) as raised:
        await ScanCompareService(estate.session).comparison(a, a, estate.project_id)

    assert raised.value.status_code == 422


async def test_two_targets_cannot_be_compared(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan("one.example.com", "first", at=old)
    b = await estate.scan("two.example.com", "second", at=now)

    with pytest.raises(HTTPException) as raised:
        await ScanCompareService(estate.session).comparison(a, b, estate.project_id)

    assert raised.value.status_code == 422
    assert "same target" in raised.value.detail[0]["msg"]


async def test_the_baseline_defaults_to_the_previous_run(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan("example.com", "first", at=old, engine=ENGINE)
    b = await estate.scan("example.com", "second", at=now, engine=ENGINE)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        None, b, estate.project_id
    )

    assert report.baseline.scan_id == a


async def test_a_holding_run_is_never_the_baseline(estate, now):
    census = await estate.scan(
        "example.com", "census", at=now - timedelta(hours=3), engine=ENGINE
    )
    browsing = await estate.scan(
        "example.com",
        "Browsing · Burp",
        at=now - timedelta(hours=1),
        config={"manual": True},
    )
    b = await estate.scan("example.com", "latest", at=now, engine=ENGINE)
    await estate.activity("census", RAN_WEB)
    await estate.activity("latest", RAN_WEB)
    service = ScanCompareService(estate.session)

    report = await service.comparison(None, b, estate.project_id)
    assert report.baseline.scan_id == census
    assert report.runs_between == 0

    with pytest.raises(HTTPException) as raised:
        await service.comparison(browsing, b, estate.project_id)
    assert raised.value.status_code == 422
    assert raised.value.detail[0]["msg"] == REFUSAL_REASON[Refusal.NO_STAGES.value]

    runs = {r.scan_id: r for r in await service.comparable(b, estate.project_id)}
    assert runs[census].comparable is True
    assert runs[browsing].comparable is False
    staged = await ScanService(estate.session).staged_ids([census, browsing])
    assert staged == {census}


async def test_a_target_with_one_run_has_nothing_to_compare(estate, now):
    b = await estate.scan("example.com", "only", at=now)

    with pytest.raises(HTTPException) as raised:
        await ScanCompareService(estate.session).comparison(None, b, estate.project_id)

    assert raised.value.status_code == 404


async def test_comparable_runs_explain_why_a_pair_is_refused(estate, now):
    old = now - timedelta(hours=2)
    await estate.scan("example.com", "census", at=old)
    await estate.scan(
        "example.com", "focused", at=now - timedelta(hours=1), scope="focused"
    )
    b = await estate.scan("example.com", "latest", at=now)
    for name in ("census", "focused", "latest"):
        await estate.activity(name, RAN_WEB)

    runs = await ScanCompareService(estate.session).comparable(b, estate.project_id)

    by_name = {r.engine_name: r for r in runs}
    assert by_name["census"].comparable is True
    assert by_name["focused"].comparable is False
    assert "focused run" in by_name["focused"].reason


async def test_a_different_scan_context_is_a_run_difference(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan("example.com", "first", at=old, engine=ENGINE)
    b = await estate.scan("example.com", "second", at=now, engine=ENGINE)
    first = await estate.session.get(Scan, a)
    second = await estate.session.get(Scan, b)
    first.context_name = "Unauthenticated"
    second.context_name = "Staff session"
    await estate.session.flush()
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    keys = {row.key: row for row in report.run_diff}
    assert keys["context"].baseline == "Unauthenticated"
    assert keys["context"].current == "Staff session"
    assert keys["context"].material is True
    assert report.comparability == Comparability.SETTINGS_DIFFER.value


async def test_intensity_and_scope_differences_are_named(estate, now):
    a, b, _ = await _pair(
        estate,
        now,
        config_a={"intensity": "normal", "excluded_subdomains": []},
        config_b={
            "intensity": "passive",
            "excluded_subdomains": ["staging.example.com"],
        },
    )
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    keys = {row.key: row for row in report.run_diff}
    assert keys["intensity"].current == "passive"
    assert keys["excluded_subdomains"].current == "staging.example.com"
    assert all(keys[k].material for k in ("intensity", "excluded_subdomains"))


async def test_a_proxy_is_reported_without_its_url(estate, now):
    a, b, _ = await _pair(
        estate,
        now,
        config_a={"proxy_url": None},
        config_b={"proxy_url": "http://user:secret@proxy.internal:8080"},
    )
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    proxy = next(row for row in report.run_diff if row.key == "proxy")
    assert (proxy.baseline, proxy.current) == ("none", "set")
    assert "secret" not in (proxy.current or "")


async def test_speed_settings_are_reported_but_not_material(estate, now):
    a, b, _ = await _pair(
        estate,
        now,
        config_a={"thread_multiplier": 1.0},
        config_b={"thread_multiplier": 2.0},
    )
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    multiplier = next(row for row in report.run_diff if row.key == "thread_multiplier")
    assert multiplier.material is False
    assert report.comparability == Comparability.LIKE_FOR_LIKE.value


async def test_runs_in_between_are_counted(estate, now):
    a = await estate.scan(
        "example.com", "first", at=now - timedelta(hours=3), engine=ENGINE
    )
    await estate.scan(
        "example.com", "middle", at=now - timedelta(hours=2), engine=ENGINE
    )
    await estate.scan(
        "example.com",
        "Browsing · Burp",
        at=now - timedelta(hours=1),
        config={"manual": True},
    )
    b = await estate.scan("example.com", "last", at=now, engine=ENGINE)
    for name in ("first", "middle", "last"):
        await estate.activity(name, RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    assert report.runs_between == 1


async def test_a_like_for_like_run_is_suggested(estate, now):
    twin = await estate.scan(
        "example.com", "twin", at=now - timedelta(hours=3), engine=ENGINE
    )
    odd = await estate.scan(
        "example.com",
        "odd",
        at=now - timedelta(hours=2),
        config={"intensity": "passive"},
        engine=ENGINE,
    )
    b = await estate.scan("example.com", "latest", at=now, engine=ENGINE)
    for name in ("twin", "odd", "latest"):
        await estate.activity(name, RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        odd, b, estate.project_id
    )

    assert report.comparability == Comparability.SETTINGS_DIFFER.value
    assert report.suggestion is not None
    assert report.suggestion.scan_id == twin


async def test_a_cancelled_run_in_the_pair_lowers_the_verdict(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan(
        "example.com", "first", at=old, status="cancelled", engine=ENGINE
    )
    b = await estate.scan("example.com", "second", at=now, engine=ENGINE)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    report = await ScanCompareService(estate.session).comparison(
        a, b, estate.project_id
    )

    assert report.comparability == Comparability.QUALITY_DIFFERS.value


async def test_the_refusal_wording_comes_from_the_definitions(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan("one.example.com", "first", at=old)
    b = await estate.scan("two.example.com", "second", at=now)

    with pytest.raises(HTTPException) as raised:
        await ScanCompareService(estate.session).comparison(a, b, estate.project_id)

    assert (
        raised.value.detail[0]["msg"] == REFUSAL_REASON[Refusal.DIFFERENT_TARGET.value]
    )


async def test_empty_text_and_null_are_the_same_value(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["a.example.com"], at=old, webserver="")
    await estate.hosts("second", ["a.example.com"], at=now, webserver=None)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    service = ScanCompareService(estate.session)
    report = await service.comparison(a, b, estate.project_id)
    rows = await service.rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[],
        page=1,
        size=50,
    )

    assert _dim(report, WEB).changed == 0
    assert rows.total == 0


async def test_a_counted_change_always_renders_a_field(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts(
        "first", ["a.example.com"], at=old, status=200, webserver="nginx"
    )
    await estate.hosts("second", ["a.example.com"], at=now, status=200, webserver="iis")
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    service = ScanCompareService(estate.session)
    report = await service.comparison(a, b, estate.project_id)
    rows = await service.rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[ChangeVerb.CHANGED.value],
        page=1,
        size=50,
    )

    assert _dim(report, WEB).changed == rows.total == 1
    assert rows.items[0].verb == ChangeVerb.CHANGED.value
    assert rows.items[0].fields


async def test_rows_prove_coverage_when_the_rollup_columns_are_wrong(estate, now):
    old = now - timedelta(hours=2)
    a = await estate.scan(
        "example.com", "first", at=old, status="cancelled", engine=ENGINE
    )
    b = await estate.scan("example.com", "second", at=now, engine=ENGINE)
    await estate.hosts("first", ["gone.example.com", "kept.example.com"], at=old)
    await estate.hosts("second", ["kept.example.com"], at=now)
    await estate.activity("first", {"subdomain_discovery": "failed"})
    await estate.activity("second", RAN_WEB)

    service = ScanCompareService(estate.session)
    report = await service.comparison(a, b, estate.project_id)
    rows = await service.rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[],
        page=1,
        size=50,
    )

    web = _dim(report, WEB)
    assert web.verdict.covered_baseline is True
    assert web.total_baseline == 2
    assert web.disappeared == 1
    assert [row.title for row in rows.items] == ["gone.example.com"]


async def test_service_pages_are_stable_across_a_shared_address(estate, now):
    a, b, old = await _pair(estate, now)
    ports = [("10.0.0.1", 8000 + n, "http") for n in range(12)]
    await estate.ports("first", [], at=old)
    await estate.ports("second", ports, at=now)
    await estate.activity("first", RAN_PORTS)
    await estate.activity("second", RAN_PORTS)

    service = ScanCompareService(estate.session)
    seen: list[str] = []
    for page in (1, 2, 3):
        result = await service.rows(
            baseline_id=a,
            current_id=b,
            project_id=estate.project_id,
            dimension=SERVICES,
            verbs=[],
            page=page,
            size=4,
        )
        seen += [row.key for row in result.items]

    assert len(seen) == len(set(seen)) == 12, "every port appears exactly once"


async def test_no_verbs_selected_returns_nothing(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com"], at=old)
    await estate.hosts("second", ["new.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    rows = await ScanCompareService(estate.session).rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[ChangeVerb.UNCONFIRMED.value],
        page=1,
        size=50,
    )

    assert rows.total == 0, "the only asked-for verb cannot occur here"
    assert rows.items == []


@pytest.mark.parametrize("unscanned", ["first", "second"])
async def test_a_dimension_one_run_did_not_scan_lists_no_rows(estate, now, unscanned):
    a, b, _ = await _pair(estate, now)
    scanned = "second" if unscanned == "first" else "first"
    await _secret(estate, scanned, "held", at=now)
    await estate.activity(scanned, RAN_WEB | RAN_SECRETS)
    await estate.activity(unscanned, RAN_WEB)

    service = ScanCompareService(estate.session)
    report = await service.comparison(a, b, estate.project_id)
    rows = await service.rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=SECRETS,
        verbs=[],
        page=1,
        size=50,
    )

    secrets = _dim(report, SECRETS)
    assert secrets.verdict.comparability == Comparability.NOT_COVERED.value
    assert rows.total == 0
    assert rows.items == []


async def test_a_rengine_check_alone_lists_no_vulnerability_rows(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.vulns(
        "first", [("takeover-a", "high")], at=old, scanner=Scanner.RENGINE.value
    )
    await estate.vulns("second", [("cve-a", "critical")], at=now)
    await estate.activity("first", RAN_WEB | {"takeover": "success"})
    await estate.activity("second", RAN_WEB | RAN_VULNS)

    rows = await ScanCompareService(estate.session).rows(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=VULNS,
        verbs=[],
        page=1,
        size=50,
    )

    assert rows.total == 0
    assert rows.items == []


async def test_the_diff_reads_as_a_unified_diff(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com", "kept.example.com"], at=old)
    await estate.hosts("second", ["kept.example.com", "new.example.com"], at=now)
    await estate.activity("first", RAN_WEB)
    await estate.activity("second", RAN_WEB)

    text = await ScanCompareService(estate.session).diff(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=None,
        verbs=[],
    )

    lines = text.splitlines()
    assert lines[0].startswith("--- ")
    assert lines[1].startswith("+++ ")
    assert any(line.startswith("@@ web_assets") for line in lines)
    assert "+ new.example.com" in lines
    assert "- gone.example.com" in lines
    assert not any(line.startswith(" kept.example.com") for line in lines)


async def test_the_diff_names_a_dimension_one_run_did_not_scan(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.vulns("first", [("cve-a", "high")], at=old)
    await estate.activity("first", RAN_VULNS)
    await estate.activity("second", RAN_WEB)

    text = await ScanCompareService(estate.session).diff(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=None,
        verbs=[],
    )

    assert "# vulnerabilities  not scanned in the later run." in text
    assert "# Coverage differs · " in text
    assert "@@ vulnerabilities" not in text


async def test_the_diff_honours_the_dimension_and_verb_filters(estate, now):
    a, b, old = await _pair(estate, now)
    await estate.hosts("first", ["gone.example.com"], at=old)
    await estate.hosts("second", ["new.example.com"], at=now)
    await estate.ports("second", [("10.0.0.1", 22, "ssh")], at=now)
    await estate.activity("first", {**RAN_WEB, **RAN_PORTS})
    await estate.activity("second", {**RAN_WEB, **RAN_PORTS})

    text = await ScanCompareService(estate.session).diff(
        baseline_id=a,
        current_id=b,
        project_id=estate.project_id,
        dimension=WEB,
        verbs=[ChangeVerb.APPEARED.value],
    )

    assert "+ new.example.com" in text
    assert "gone.example.com" not in text
    assert "@@ services" not in text
