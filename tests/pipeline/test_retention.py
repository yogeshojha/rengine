from __future__ import annotations

import os
import uuid
from datetime import timedelta

import pytest
import sqlalchemy as sa

from shared.definitions.retention import ORPHAN_GRACE_SECONDS
from shared.enums.activity import ActivityEvent
from shared.enums.scan import ScanScope, ScanStatus
from shared.models.activity_log import ActivityLog
from shared.models.export import Export
from shared.models.http_asset import HttpAsset
from shared.models.instance_settings import InstanceSettings
from shared.models.scan import Scan
from shared.models.subdomain import Subdomain
from shared.services import retention

pytestmark = pytest.mark.pipeline

FOCUSED = ScanScope.FOCUSED.value


@pytest.fixture(autouse=True)
def roots(tmp_path, monkeypatch):
    media, exports = tmp_path / "media", tmp_path / "exports"
    media.mkdir()
    exports.mkdir()
    monkeypatch.setattr(retention, "MEDIA_ROOT", media)
    monkeypatch.setattr(retention, "EXPORT_ROOT", str(exports))
    return media, exports


async def _windows(session, *, scans: int, shots: int) -> None:
    session.add(
        InstanceSettings(
            singleton_key="instance",
            scan_history_retention_days=scans,
            screenshot_retention_days=shots,
        )
    )
    await session.flush()


async def _run(durable_estate, **windows) -> retention.RetentionResult:
    await _windows(durable_estate.session, **windows)
    return await durable_estate.session.run_sync(retention.enforce)


async def _scan_ids(session) -> set:
    return set(await session.scalars(sa.select(Scan.id)))


async def _nest(estate, child: str, parent: str) -> None:
    await estate.session.execute(
        sa.update(Scan)
        .where(Scan.id == estate.scans[child])
        .values(parent_scan_id=estate.scans[parent])
    )
    await estate.session.flush()


def _aged(path) -> None:
    path.mkdir(parents=True)
    stamp = path.stat().st_mtime - ORPHAN_GRACE_SECONDS - 60
    os.utime(path, (stamp, stamp))


async def test_a_run_inside_the_window_is_kept(durable_estate, now):
    await durable_estate.scan("example.com", "recent", at=now - timedelta(days=5))
    await durable_estate.hosts("recent", ["a.example.com"], at=now - timedelta(days=5))

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.scans_removed == 0
    assert durable_estate.scans["recent"] in await _scan_ids(durable_estate.session)


async def test_a_run_past_the_window_goes_with_its_rows(durable_estate, now):
    old = now - timedelta(days=200)
    await durable_estate.scan("example.com", "ancient", at=old)
    await durable_estate.hosts("ancient", ["a.example.com", "b.example.com"], at=old)
    await durable_estate.scan("example.com", "recent", at=now)
    await durable_estate.hosts("recent", ["a.example.com"], at=now)

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.scans_removed == 1
    remaining = await _scan_ids(durable_estate.session)
    assert durable_estate.scans["ancient"] not in remaining
    assert durable_estate.scans["recent"] in remaining
    left = await durable_estate.session.scalars(
        sa.select(Subdomain.id).where(
            Subdomain.scan_id == durable_estate.scans["ancient"]
        )
    )
    assert not list(left)


async def test_a_target_never_loses_its_only_run(durable_estate, now):
    old = now - timedelta(days=400)
    await durable_estate.scan("example.com", "only", at=old)
    await durable_estate.hosts("only", ["a.example.com"], at=old)

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.scans_removed == 0
    assert result.scans_kept_newest == 1
    assert durable_estate.scans["only"] in await _scan_ids(durable_estate.session)


async def test_a_running_scan_is_never_deleted(durable_estate, now):
    old = now - timedelta(days=400)
    await durable_estate.scan("example.com", "keeper", at=now)
    await durable_estate.scan(
        "example.com", "inflight", at=old, status=ScanStatus.RUNNING.value
    )

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.scans_removed == 0
    assert durable_estate.scans["inflight"] in await _scan_ids(durable_estate.session)


async def test_zero_keeps_everything(durable_estate, now):
    old = now - timedelta(days=4000)
    await durable_estate.scan("example.com", "ancient", at=old)
    await durable_estate.scan("example.com", "recent", at=now)

    result = await _run(durable_estate, scans=0, shots=0)

    assert result.scans_removed == 0
    assert result.media_removed == 0
    assert len(await _scan_ids(durable_estate.session)) == 2


async def test_each_target_keeps_its_own_newest(durable_estate, now):
    old = now - timedelta(days=400)
    older = now - timedelta(days=800)
    for target in ("one.com", "two.com"):
        await durable_estate.scan(target, f"{target}-old", at=older)
        await durable_estate.scan(target, f"{target}-new", at=old)

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.scans_removed == 2
    assert result.scans_kept_newest == 2
    remaining = await _scan_ids(durable_estate.session)
    assert durable_estate.scans["one.com-new"] in remaining
    assert durable_estate.scans["two.com-new"] in remaining
    assert durable_estate.scans["one.com-old"] not in remaining
    assert durable_estate.scans["two.com-old"] not in remaining


async def test_evidence_ages_out_before_the_run_does(durable_estate, now):
    old = now - timedelta(days=60)
    await durable_estate.scan("example.com", "keeper", at=now)
    await durable_estate.scan("example.com", "aged", at=old)
    await durable_estate.assets(
        "aged", ["a.example.com", "b.example.com"], at=old, body="<html>secret</html>"
    )

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.scans_removed == 0
    assert result.bodies_removed == 2
    left = await durable_estate.session.scalars(
        sa.select(HttpAsset.response_body).where(
            HttpAsset.scan_id == durable_estate.scans["aged"]
        )
    )
    assert list(left) == [None, None]


async def test_evidence_inside_the_window_is_kept(durable_estate, now):
    await durable_estate.scan("example.com", "recent", at=now)
    await durable_estate.assets(
        "recent", ["a.example.com"], at=now, body="<html>x</html>"
    )

    result = await _run(durable_estate, scans=90, shots=30)

    assert result.bodies_removed == 0
    body = await durable_estate.session.scalar(
        sa.select(HttpAsset.response_body).where(
            HttpAsset.scan_id == durable_estate.scans["recent"]
        )
    )
    assert body == "<html>x</html>"


async def test_the_identity_survives_the_evidence(durable_estate, now):
    old = now - timedelta(days=60)
    await durable_estate.scan("example.com", "keeper", at=now)
    await durable_estate.scan("example.com", "aged", at=old)
    await durable_estate.assets(
        "aged",
        ["a.example.com"],
        at=old,
        body="<html>x</html>",
        content_hash="deadbeef",
    )

    await _run(durable_estate, scans=90, shots=30)

    row = (
        await durable_estate.session.execute(
            sa.select(HttpAsset.response_body, HttpAsset.content_hash).where(
                HttpAsset.scan_id == durable_estate.scans["aged"]
            )
        )
    ).one()
    assert row.response_body is None
    assert row.content_hash == "deadbeef"


async def test_the_newest_completed_census_outlives_a_cancelled_one(
    durable_estate, now
):
    await durable_estate.scan("example.com", "covering", at=now - timedelta(days=40))
    await durable_estate.scan(
        "example.com",
        "cancelled",
        at=now - timedelta(days=35),
        status=ScanStatus.CANCELLED.value,
    )
    await durable_estate.scan("example.com", "follow-up", at=now, scope=FOCUSED)

    result = await _run(durable_estate, scans=30, shots=0)

    assert result.scans_removed == 0
    remaining = await _scan_ids(durable_estate.session)
    assert durable_estate.scans["covering"] in remaining
    assert durable_estate.scans["cancelled"] in remaining


@pytest.mark.parametrize(
    ("child_status", "child_age"),
    [(ScanStatus.COMPLETED.value, 1), (ScanStatus.RUNNING.value, 200)],
)
async def test_a_parent_stays_while_a_nested_run_stays(
    durable_estate, now, child_status, child_age
):
    await durable_estate.scan("example.com", "parent", at=now - timedelta(days=100))
    await durable_estate.scan("example.com", "newer", at=now - timedelta(days=95))
    await durable_estate.scan(
        "example.com",
        "child",
        at=now - timedelta(days=child_age),
        status=child_status,
        scope=FOCUSED,
    )
    await _nest(durable_estate, "child", "parent")

    result = await _run(durable_estate, scans=90, shots=0)

    assert result.scans_removed == 0
    remaining = await _scan_ids(durable_estate.session)
    assert durable_estate.scans["parent"] in remaining
    assert durable_estate.scans["child"] in remaining


async def test_a_removed_parent_counts_and_clears_its_nested_runs(
    durable_estate, now, roots
):
    media, exports = roots
    old = now - timedelta(days=200)
    await durable_estate.scan("example.com", "parent", at=old)
    await durable_estate.scan("example.com", "child", at=old, scope=FOCUSED)
    await durable_estate.scan("example.com", "keeper", at=now)
    await _nest(durable_estate, "child", "parent")
    child = durable_estate.scans["child"]
    export = Export(
        project_id=durable_estate.project_id, dimension="subdomains", scan_id=child
    )
    durable_estate.session.add_all(
        [
            export,
            ActivityLog(
                event_type=ActivityEvent.SCAN_COMPLETED,
                title="Scan completed",
                project_id=durable_estate.project_id,
                scan_id=child,
            ),
        ]
    )
    await durable_estate.session.flush()
    (media / str(child)).mkdir()
    (exports / str(export.id)).mkdir()

    result = await _run(durable_estate, scans=90, shots=0)

    assert result.scans_removed == 2
    assert result.activity_removed == 1
    assert await _scan_ids(durable_estate.session) == {durable_estate.scans["keeper"]}
    assert not (media / str(child)).exists()
    assert not (exports / str(export.id)).exists()


async def test_files_of_deleted_runs_and_exports_are_swept(durable_estate, now, roots):
    media, exports = roots
    live = await durable_estate.scan("example.com", "live", at=now)
    _aged(media / str(live))
    _aged(media / "toolbox")
    orphan = media / str(uuid.uuid4())
    _aged(orphan)
    fresh = media / str(uuid.uuid4())
    fresh.mkdir()
    dropped = exports / str(uuid.uuid4())
    _aged(dropped)

    result = await _run(durable_estate, scans=0, shots=0)

    assert result.orphans_removed == 2
    assert sorted(p.name for p in media.iterdir()) == sorted(
        [str(live), "toolbox", fresh.name]
    )
    assert not dropped.exists()


async def test_a_run_nested_after_the_listing_holds_its_parent(
    durable_estate, now, roots, monkeypatch
):
    media, _ = roots
    parent = await durable_estate.scan(
        "example.com", "parent", at=now - timedelta(days=200)
    )
    await durable_estate.scan("example.com", "newer", at=now - timedelta(days=150))
    child = await durable_estate.scan(
        "example.com",
        "child",
        at=now,
        status=ScanStatus.RUNNING.value,
        scope=FOCUSED,
    )
    await _nest(durable_estate, "child", "parent")
    (media / str(child)).mkdir()
    monkeypatch.setattr(retention, "_expired_scans", lambda *_: [parent])

    result = await _run(durable_estate, scans=90, shots=0)

    assert result.scans_removed == 0
    remaining = await _scan_ids(durable_estate.session)
    assert {parent, child} <= remaining
    assert (media / str(child)).exists()
