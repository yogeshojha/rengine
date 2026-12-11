"""Secret values masked for an account without Secret values, counts unchanged."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.api.deps import get_current_user
from app.config import API_V1_PREFIX
from app.core.database import get_session
from app.main import app
from app.services.http_asset import HttpAssetService
from app.services.scan_compare import SPECS, ScanCompareService
from app.services.secret import SecretService, masked_value
from app.services.vulnerability import VulnerabilityService, withhold_findings
from shared.definitions.asset_query import SECRET_GROUP_DIMENSIONS
from shared.definitions.exports import BUNDLE
from shared.definitions.features import DEFAULT_FEATURES, SECRETS_MASKED, Feature
from shared.definitions.secrets import VALUE_GROUPING, SecretGroup
from shared.definitions.surface import SurfaceDimension
from shared.models.export import Export
from shared.models.http_asset import HttpAsset
from shared.models.secret import Secret, SecretFilter, SecretSighting
from shared.models.vulnerability import Vulnerability
from shared.services.asset_query import QueryScope
from shared.services.scan_resolve import MASK
from shared.services.secret_values import (
    EVERY_HOST,
    by_host,
    finding_host,
    values_for,
    withheld_extracted,
    withheld_text,
)
from shared.services.tool_output import EXTRACTED_FIELD as EXTRACTED
from shared.utils.datetime import utc_now

pytestmark = pytest.mark.api

VALUE = "zq7Kd2Lm9Pw4Xr8Tn3Vb6Hj1Sg5Fc0Ya"
CONTEXT = f'<div data-token="{VALUE}"></div>'


# ---------- the text a sheet shows ----------


def test_the_value_leaves_its_context():
    shown = withheld_text(CONTEXT, [VALUE])
    assert VALUE not in shown
    assert MASK in shown
    assert shown.startswith("<div data-token=")


def test_a_value_cut_short_by_the_context_window_is_masked_to_the_end():
    shown = withheld_text(f"lead {VALUE[:20]}", [VALUE])
    assert VALUE[:20] not in shown
    assert shown == f"lead {MASK}"


def test_a_lowercased_value_is_masked_whatever_its_case_in_the_page():
    shown = withheld_text("Contact Alice@Corp.Example today", ["alice@corp.example"])
    assert "Alice@Corp.Example" not in shown


def test_every_occurrence_and_every_other_secret_is_masked():
    other = "AKIA" + "IOSFODNN7EXAMPLE"
    shown = withheld_text(f"{VALUE} and {VALUE} beside {other}", [VALUE])
    assert VALUE not in shown
    assert other not in shown


def test_no_context_stays_none():
    assert withheld_text(None, [VALUE]) is None
    assert withheld_text("", [VALUE]) == ""


def _row() -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        scan_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        fingerprint="f" * 16,
        kind="generic",
        group="auth",
        vendor="",
        state="exposed",
        is_secret=True,
        value=VALUE,
        subject=None,
        meta={},
        host="app.example.com",
        url="https://app.example.com/main.js",
        http_asset_id=None,
        source="body",
        sightings=1,
        hosts=1,
        discovered_at=utc_now(),
    )


def test_a_withheld_read_carries_the_mask_alone():
    service = SecretService(session=None)
    read = service._to_read(
        _row(), target_value=None, is_new=False, masked=True, withheld=True
    )
    assert read.value == MASK
    listed = service._to_read(_row(), target_value=None, is_new=False, masked=True)
    assert listed.value == masked_value(VALUE)


def test_a_comparison_names_a_secret_by_the_mask():
    spec = SPECS[SurfaceDimension.SECRETS.value]
    values = {"value": VALUE, "fingerprint": "f" * 16, "host": "a.example.com"}
    assert ScanCompareService(None, secrets_masked=True)._title(spec, values) == MASK
    assert ScanCompareService(None)._title(spec, values) == VALUE


def test_a_comparison_masks_extracted_values():
    spec = SPECS[SurfaceDimension.VULNERABILITIES.value]
    before = {EXTRACTED: ["a"]}
    after = {EXTRACTED: ["a", VALUE]}

    def extracted(service):
        return [
            f.after
            for f in service._fields(spec, before, after)
            if f.field == EXTRACTED
        ]

    assert extracted(ScanCompareService(None, secrets_masked=True)) == [MASK]
    assert VALUE in extracted(ScanCompareService(None))[0]


def test_a_widespread_value_is_withheld_on_every_host():
    found = by_host(
        [
            SimpleNamespace(host="a.example.com", value="short"),
            SimpleNamespace(host=EVERY_HOST, value=VALUE),
        ]
    )
    assert values_for(found, "a.example.com") == [VALUE, "short"]
    assert values_for(found, "b.example.com") == [VALUE]
    assert values_for({}, None) == []


def test_a_credential_check_extracts_the_mask_alone():
    assert withheld_extracted([VALUE, "b"], "generic-token-disclosure", [], []) == [
        MASK,
        MASK,
    ]
    assert withheld_extracted(["nginx/1.25"], "tech-detect", ["tech"], []) == [
        "nginx/1.25"
    ]
    assert withheld_extracted([f"id {VALUE}"], "tech-detect", ["tech"], [VALUE]) == [
        f"id {MASK}"
    ]


def test_a_finding_is_filed_under_its_host_or_its_url():
    assert finding_host("a.example.com", "https://b.example.com/") == "a.example.com"
    assert finding_host(None, "https://b.example.com:8443/x") == "b.example.com"
    assert finding_host(None, "http://[::1") == ""
    assert finding_host(None, None) == ""


def test_the_value_grouping_is_a_served_dimension():
    assert VALUE_GROUPING in {d.key for d in SECRET_GROUP_DIMENSIONS}


# ---------- the service ----------


async def _secret(estate, now) -> tuple[uuid.UUID, uuid.UUID]:
    scan_id = await estate.scan("example.com", "run", at=now)
    target_id = estate.targets["example.com"]
    secret = Secret(
        project_id=estate.project_id,
        scan_id=scan_id,
        target_id=target_id,
        fingerprint=uuid.uuid4().hex,
        kind="generic",
        group=SecretGroup.AUTH.value,
        value=VALUE,
        context=CONTEXT,
        host="www.example.com",
        url="https://www.example.com/app.js",
        discovered_at=now,
    )
    estate.session.add(secret)
    await estate.session.flush()
    estate.session.add(
        SecretSighting(
            secret_id=secret.id,
            scan_id=scan_id,
            target_id=target_id,
            project_id=estate.project_id,
            host="www.example.com",
            url="https://www.example.com/app.js",
            context=CONTEXT,
        )
    )
    await estate.session.flush()
    return scan_id, secret.id


async def test_a_withheld_page_counts_the_same_rows(estate, now):
    scan_id, _ = await _secret(estate, now)
    service = SecretService(estate.session)
    scope = QueryScope((scan_id,), project_id=estate.project_id)

    shown = await service.search(scope, SecretFilter())
    withheld = await service.search(scope, SecretFilter(), withheld=True)

    assert withheld.total == shown.total == 1
    assert (shown.values_masked, withheld.values_masked) == (False, True)
    assert [r.value for r in withheld.items] == [MASK]
    assert shown.items[0].value == masked_value(VALUE)


async def test_a_withheld_sheet_masks_the_value_and_its_context(estate, now):
    scan_id, secret_id = await _secret(estate, now)
    service = SecretService(estate.session)
    scope = QueryScope((scan_id,), project_id=estate.project_id)

    withheld = await service.detail(scope, secret_id, withheld=True)
    assert withheld.value == MASK
    assert withheld.values_masked is True
    assert VALUE not in (withheld.context or "")
    assert all(VALUE not in (s.context or "") for s in withheld.sightings_shown)
    assert len(withheld.sightings_shown) == 1

    shown = await service.detail(scope, secret_id)
    assert shown.value == VALUE
    assert shown.values_masked is False
    assert shown.context == CONTEXT


HEADER = f"HTTP/1.1 200 OK\r\nX-Api-Key: {VALUE}\r\n"
BODY = f"<script>var key = '{VALUE}';</script>"


async def _exposed(estate, now) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """A scan whose web asset and finding both carry the secret it read."""
    scan_id, _ = await _secret(estate, now)
    await estate.assets("run", ["www.example.com"], at=now, body=BODY)
    asset = await estate.session.scalar(
        select(HttpAsset).where(HttpAsset.scan_id == scan_id)
    )
    asset.raw_response_header = HEADER
    asset.response_headers = {"x_api_key": VALUE}
    asset.body_preview = BODY
    await estate.vulns(
        "run",
        [("leak-fp", "high")],
        at=now,
        host="www.example.com",
        template="exposed-token",
        tags=["token"],
    )
    finding = await estate.session.scalar(
        select(Vulnerability).where(Vulnerability.scan_id == scan_id)
    )
    finding.request = "GET /app.js HTTP/1.1\r\nHost: www.example.com\r\n\r\n"
    finding.response = f"{HEADER}\r\n{BODY}"
    finding.curl_command = "curl https://www.example.com/app.js"
    finding.extracted_results = [VALUE]
    await estate.session.flush()
    return scan_id, asset.id, finding.id


async def test_a_withheld_web_asset_masks_its_response(estate, now):
    _, asset_id, _ = await _exposed(estate, now)
    service = HttpAssetService(estate.session)

    withheld = await service.get(asset_id, estate.project_id, withheld=True)
    assert withheld.values_masked is True
    assert VALUE not in withheld.model_dump_json()
    assert MASK in withheld.response_body
    assert MASK in withheld.raw_response_header

    shown = await service.get(asset_id, estate.project_id)
    assert shown.values_masked is False
    assert VALUE in shown.response_body


async def test_a_withheld_finding_masks_its_proof(estate, now):
    scan_id, _, finding_id = await _exposed(estate, now)
    scope = QueryScope((scan_id,), project_id=estate.project_id)
    service = VulnerabilityService(estate.session)

    read = await service.get(scope, finding_id)
    assert VALUE in read.response
    await withhold_findings(estate.session, [read])
    assert read.values_masked is True
    assert VALUE not in read.model_dump_json()
    assert read.extracted_results == [MASK]
    assert read.curl_command == "curl https://www.example.com/app.js"


# ---------- the routes ----------


@pytest.fixture
async def as_user(estate):
    held: dict[str, object] = {}

    async def session():
        yield estate.session

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_current_user] = lambda: held["user"]

    async def send(user, method, path, params=None, body=None):
        held["user"] = user
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            return await c.request(
                method, API_V1_PREFIX + path, params=params or {}, json=body
            )

    yield send
    app.dependency_overrides.clear()


def _without_secrets() -> list[str]:
    return [f.value for f in DEFAULT_FEATURES if f is not Feature.SECRETS]


async def test_the_routes_mask_for_an_account_without_secret_values(
    estate, now, as_user
):
    scan_id, secret_id = await _secret(estate, now)
    restricted = await estate.member(estate.project_id, features=_without_secrets())
    holder = await estate.member(estate.project_id)
    params = {"scan_id": str(scan_id)}

    page = await as_user(restricted, "POST", "/secrets/search", params, {})
    assert page.status_code == 200, page.text
    assert page.json()["total"] == 1
    assert page.json()["values_masked"] is True
    assert [r["value"] for r in page.json()["items"]] == [MASK]

    counts = await as_user(
        restricted, "POST", "/secrets/search/counts", params, {"queries": ["", ""]}
    )
    held_counts = await as_user(
        holder, "POST", "/secrets/search/counts", params, {"queries": ["", ""]}
    )
    assert counts.json() == held_counts.json()

    sheet = await as_user(restricted, "GET", f"/secrets/{secret_id}", params)
    assert sheet.status_code == 200, sheet.text
    assert sheet.json()["value"] == MASK
    assert sheet.json()["values_masked"] is True
    assert VALUE not in sheet.text

    held = await as_user(holder, "GET", f"/secrets/{secret_id}", params)
    assert held.json()["value"] == VALUE
    assert held.json()["values_masked"] is False


async def test_the_routes_mask_bodies_and_proof_for_an_account_without_secret_values(
    estate, now, as_user
):
    scan_id, asset_id, finding_id = await _exposed(estate, now)
    restricted = await estate.member(estate.project_id, features=_without_secrets())
    holder = await estate.member(estate.project_id)
    project = {"project_id": str(estate.project_id)}
    scan = {"scan_id": str(scan_id)}
    reads = (
        ("GET", f"/http-assets/{asset_id}", project, None),
        ("GET", f"/vulnerabilities/{finding_id}", scan, None),
        ("POST", "/vulnerabilities/search", scan, {}),
    )

    for method, path, params, body in reads:
        masked = await as_user(restricted, method, path, params, body)
        assert masked.status_code == 200, masked.text
        assert VALUE not in masked.text, path
        assert '"values_masked":true' in masked.text, path

        shown = await as_user(holder, method, path, params, body)
        assert shown.status_code == 200, shown.text
        assert VALUE in shown.text, path

    page = await as_user(restricted, "POST", "/vulnerabilities/search", scan, {})
    held = await as_user(holder, "POST", "/vulnerabilities/search", scan, {})
    assert page.json()["total"] == held.json()["total"] == 1


async def test_grouping_by_value_is_refused_without_secret_values(estate, now, as_user):
    scan_id, _ = await _secret(estate, now)
    restricted = await estate.member(estate.project_id, features=_without_secrets())
    holder = await estate.member(estate.project_id)

    def params(key):
        return {"scan_id": str(scan_id), "group_by": key}

    refused = await as_user(
        restricted, "POST", "/secrets/search/groups", params(VALUE_GROUPING), {}
    )
    assert (refused.status_code, refused.json()["detail"]) == (403, SECRETS_MASKED)

    by_kind = await as_user(
        restricted, "POST", "/secrets/search/groups", params("secret"), {}
    )
    assert by_kind.status_code == 200, by_kind.text

    grouped = await as_user(
        holder, "POST", "/secrets/search/groups", params(VALUE_GROUPING), {}
    )
    assert grouped.status_code == 200, grouped.text
    assert VALUE not in grouped.text


async def test_a_file_holding_unmasked_values_is_refused_without_them(estate, as_user):
    restricted = await estate.member(estate.project_id, features=_without_secrets())
    holder = await estate.member(estate.project_id)

    async def export(dimension, owner, evidence=False, masked=False) -> str:
        row = Export(
            project_id=estate.project_id,
            created_by=owner.id,
            dimension=dimension,
            include_evidence=evidence,
            masked=masked,
        )
        estate.session.add(row)
        await estate.session.flush()
        return f"/exports/{row.id}/download"

    params = {"project_id": str(estate.project_id)}
    findings = SurfaceDimension.VULNERABILITIES.value
    theirs = await export(SurfaceDimension.SECRETS.value, holder)
    bundle = await export(BUNDLE, holder)
    mine = await export(SurfaceDimension.SECRETS.value, restricted, masked=True)
    proof = await export(findings, holder, evidence=True)
    hosts = await export(SurfaceDimension.WEB_ASSETS.value, holder)
    bare = await export(findings, holder)

    for url in (theirs, bundle, proof):
        refused = await as_user(restricted, "GET", url, params)
        assert (refused.status_code, refused.json()["detail"]) == (403, SECRETS_MASKED)
    for user, url in (
        (restricted, hosts),
        (restricted, bare),
        (restricted, mine),
        (holder, theirs),
    ):
        unfiled = await as_user(user, "GET", url, params)
        assert unfiled.status_code == 404, unfiled.text
