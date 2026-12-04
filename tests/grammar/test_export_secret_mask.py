"""An export of secrets writes the mask for a requester without Secret values."""

from __future__ import annotations

import csv
import tempfile
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from shared.definitions.exports import BUNDLE
from shared.definitions.features import DEFAULT_FEATURES, SELF, Feature, not_granted
from shared.definitions.secrets import VALUE_GROUPING, SecretGroup
from shared.definitions.surface import SurfaceDimension
from shared.models.secret import Secret
from shared.models.vulnerability import Vulnerability
from shared.services.asset_export import columns, runner
from shared.services.asset_query import QueryScope
from shared.services.features import refusal_sync
from shared.services.scan_resolve import MASK
from shared.utils.datetime import utc_now

pytestmark = pytest.mark.grammar

SECRETS = SurfaceDimension.SECRETS.value
VALUE = "zq7Kd2Lm9Pw4Xr8Tn3Vb6Hj1Sg5Fc0Ya"
MIRROR = Path("/app/frontend-config/secrets.ts")


def test_the_value_grouping_is_mirrored():
    text = MIRROR.read_text()
    assert f"export const VALUE_GROUPING = '{VALUE_GROUPING}';" in text


def test_only_the_value_column_is_withheld():
    row = {"value": VALUE, "kind": "generic", "host": "a.example.com"}
    assert columns.withhold(SECRETS, dict(row)) == {**row, "value": MASK}
    assert columns.withhold(SECRETS, {"value": None}) == {"value": None}
    web = {"name": "a.example.com"}
    assert columns.withhold(SurfaceDimension.WEB_ASSETS.value, dict(web)) == web


def test_a_secrets_file_a_bundle_and_proof_can_carry_values():
    findings = SurfaceDimension.VULNERABILITIES.value
    assert columns.holds_secret_values(SECRETS)
    assert columns.holds_secret_values(BUNDLE)
    assert columns.holds_secret_values(findings, evidence=True)
    assert not columns.holds_secret_values(findings)
    assert not columns.holds_secret_values(SurfaceDimension.WEB_ASSETS.value)


def test_proof_columns_lose_the_values_they_carry():
    findings = SurfaceDimension.VULNERABILITIES.value
    row = {"host": "a.example.com", "response": f"token={VALUE}", "request": None}
    withheld = columns.withhold(findings, dict(row), [VALUE])
    assert VALUE not in withheld["response"]
    assert withheld["request"] is None
    assert withheld["host"] == "a.example.com"


async def _export(
    estate,
    *,
    withheld: bool,
    export_format: str = "csv",
    dimension: str = SECRETS,
    evidence: bool = False,
) -> str:
    scope = QueryScope((estate.scans["run"],), project_id=estate.project_id)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"rows.{export_format}"
        result = await estate.session.run_sync(
            lambda s: runner.run(
                s,
                dimension=dimension,
                scope=scope,
                filters={},
                now=utc_now(),
                export_format=export_format,
                path=path,
                project_id=estate.project_id,
                include_evidence=evidence,
                withheld=withheld,
            )
        )
        assert result.rows == 1
        return path.read_text()


async def _seed(estate, now) -> None:
    scan_id = await estate.scan("example.com", "run", at=now)
    estate.session.add(
        Secret(
            project_id=estate.project_id,
            scan_id=scan_id,
            target_id=estate.targets["example.com"],
            fingerprint=uuid.uuid4().hex,
            kind="generic",
            group=SecretGroup.AUTH.value,
            value=VALUE,
            host="www.example.com",
            url="https://www.example.com/app.js",
            discovered_at=now,
        )
    )
    await estate.session.commit()


async def test_a_withheld_export_writes_the_mask(durable_estate, now):
    await _seed(durable_estate, now)

    withheld = await _export(durable_estate, withheld=True)
    rows = list(csv.DictReader(withheld.lstrip("\ufeff").splitlines()))
    assert [r["value"] for r in rows] == [MASK]
    assert VALUE not in withheld
    assert rows[0]["host"] == "www.example.com"

    assert MASK in await _export(durable_estate, withheld=True, export_format="txt")
    assert VALUE in await _export(durable_estate, withheld=False)


async def test_a_withheld_export_masks_the_proof_it_carries(durable_estate, now):
    await _seed(durable_estate, now)
    await durable_estate.vulns(
        "run", [("leak-fp", "high")], at=now, host="www.example.com"
    )
    finding = await durable_estate.session.scalar(
        select(Vulnerability).where(
            Vulnerability.scan_id == durable_estate.scans["run"]
        )
    )
    finding.response = f"HTTP/1.1 200 OK\r\n\r\nvar key = '{VALUE}';"
    await durable_estate.session.commit()

    findings = SurfaceDimension.VULNERABILITIES.value
    withheld = await _export(
        durable_estate, withheld=True, dimension=findings, evidence=True
    )
    assert VALUE not in withheld
    assert MASK in withheld
    shown = await _export(
        durable_estate, withheld=False, dimension=findings, evidence=True
    )
    assert VALUE in shown


async def test_the_requester_decides_the_mask(flush_only, estate):
    holder = await estate.member(estate.project_id)
    restricted = await estate.member(
        estate.project_id,
        features=[f.value for f in DEFAULT_FEATURES if f is not Feature.SECRETS],
    )

    def refused(user_id):
        return flush_only.run_sync(
            lambda s: refusal_sync(s, user_id, Feature.SECRETS, SELF)
        )

    assert await refused(holder.id) is None
    assert await refused(estate.user_id) is None
    assert await refused(restricted.id) == not_granted(Feature.SECRETS)
    assert await refused(None) is not None
