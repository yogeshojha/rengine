from __future__ import annotations

import pytest
from sqlalchemy import select, update

from app.services import scan as scan_service
from app.services.scan import ScanService
from app.services.target import TargetService
from shared.enums.activity import ActivityEvent
from shared.enums.scan import ScanScope, ScanStatus
from shared.models.activity_log import ActivityLog
from shared.models.export import Export
from shared.models.scan import Scan
from shared.services import retention
from shared.services.project_access import EVERY_PROJECT

pytestmark = pytest.mark.api


@pytest.fixture
def roots(estate, tmp_path, monkeypatch):
    monkeypatch.setattr(estate.session, "commit", estate.session.flush)
    media, exports = tmp_path / "media", tmp_path / "exports"
    monkeypatch.setattr(retention, "MEDIA_ROOT", media)
    monkeypatch.setattr(retention, "EXPORT_ROOT", str(exports))
    return media, exports


async def _files(estate, media, exports, scan_ids, **export) -> Export:
    row = Export(project_id=estate.project_id, dimension="subdomains", **export)
    estate.session.add(row)
    for sid in scan_ids:
        (media / str(sid) / "screenshot").mkdir(parents=True)
        estate.session.add(
            ActivityLog(
                event_type=ActivityEvent.SCAN_COMPLETED,
                title="Scan completed",
                project_id=estate.project_id,
                scan_id=sid,
            )
        )
    await estate.session.flush()
    (exports / str(row.id)).mkdir(parents=True)
    return row


async def test_deleting_a_run_removes_its_trail_and_files(estate, now, roots):
    media, exports = roots
    parent = await estate.scan("example.com", "parent", at=now)
    child = await estate.scan(
        "example.com", "child", at=now, scope=ScanScope.FOCUSED.value
    )
    kept = await estate.scan("example.com", "kept", at=now)
    await estate.session.execute(
        update(Scan).where(Scan.id == child).values(parent_scan_id=parent)
    )
    export = await _files(estate, media, exports, (parent, child, kept), scan_id=child)

    await ScanService(estate.session).delete(parent, estate.project_id)

    assert set(await estate.session.scalars(select(ActivityLog.scan_id))) == {kept}
    assert [p.name for p in media.iterdir()] == [str(kept)]
    assert not (exports / str(export.id)).exists()


async def test_deleting_a_run_stops_its_open_nested_runs(
    estate, now, roots, monkeypatch
):
    revoked: list[list[str]] = []
    admitted: list[bool] = []
    monkeypatch.setattr(scan_service, "revoke_scan_tasks", revoked.append)
    monkeypatch.setattr(
        scan_service, "dispatch_scan_admission", lambda: admitted.append(True)
    )
    parent = await estate.scan("example.com", "parent", at=now)
    for name, state, tasks in (
        ("running", ScanStatus.RUNNING.value, ["run-1"]),
        ("pending", ScanStatus.PENDING.value, ["pend-1"]),
        ("done", ScanStatus.COMPLETED.value, ["done-1"]),
    ):
        child = await estate.scan(
            "example.com", name, at=now, status=state, scope=ScanScope.FOCUSED.value
        )
        await estate.session.execute(
            update(Scan)
            .where(Scan.id == child)
            .values(parent_scan_id=parent, celery_task_ids=tasks)
        )

    await ScanService(estate.session).delete(parent, estate.project_id)

    assert [sorted(ids) for ids in revoked] == [["pend-1", "run-1"]]
    assert admitted == [True]


async def _open_child(estate, now, parent) -> None:
    child = await estate.scan(
        "example.com",
        "running",
        at=now,
        status=ScanStatus.RUNNING.value,
        scope=ScanScope.FOCUSED.value,
    )
    await estate.session.execute(
        update(Scan)
        .where(Scan.id == child)
        .values(parent_scan_id=parent, celery_task_ids=["run-1"])
    )


async def test_deleting_a_run_revokes_after_the_commit(estate, now, roots, monkeypatch):
    events: list[str] = []
    flush = estate.session.flush

    async def commit():
        await flush()
        events.append("commit")

    monkeypatch.setattr(estate.session, "commit", commit)
    monkeypatch.setattr(
        scan_service, "revoke_scan_tasks", lambda _ids: events.append("revoke")
    )
    monkeypatch.setattr(scan_service, "dispatch_scan_admission", lambda: None)
    parent = await estate.scan("example.com", "parent", at=now)
    await _open_child(estate, now, parent)

    await ScanService(estate.session).delete(parent, estate.project_id)

    assert events == ["commit", "revoke"]


async def test_a_failed_delete_leaves_the_queue_alone(estate, now, roots, monkeypatch):
    revoked: list[list[str]] = []
    admitted: list[bool] = []

    async def commit():
        raise TimeoutError

    monkeypatch.setattr(estate.session, "commit", commit)
    monkeypatch.setattr(scan_service, "revoke_scan_tasks", revoked.append)
    monkeypatch.setattr(
        scan_service, "dispatch_scan_admission", lambda: admitted.append(True)
    )
    parent = await estate.scan("example.com", "parent", at=now)
    await _open_child(estate, now, parent)

    with pytest.raises(TimeoutError):
        await ScanService(estate.session).delete(parent, estate.project_id)

    assert revoked == []
    assert admitted == []


async def test_deleting_a_target_removes_its_files(estate, now, roots):
    media, exports = roots
    gone = await estate.scan("gone.example", "gone", at=now)
    kept = await estate.scan("kept.example", "kept", at=now)
    export = await _files(
        estate, media, exports, (gone, kept), target_id=estate.targets["gone.example"]
    )

    await TargetService(estate.session).delete_target(
        str(estate.targets["gone.example"]), access=EVERY_PROJECT
    )

    assert [p.name for p in media.iterdir()] == [str(kept)]
    assert not (exports / str(export.id)).exists()
