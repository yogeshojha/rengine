from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete, select

from app.services import issue_tracking
from app.services.issue_tracking import IssueFilingService
from app.services.target_summary import TargetSummaryService
from app.services.watch import WatchService
from shared.definitions.features import (
    DEFAULT_FEATURES,
    NO_PROJECT_ACCESS,
    Feature,
    sentence,
)
from shared.definitions.issue_trackers import FilingState, TrackerKind
from shared.definitions.launch import CONTEXT_NOUN, CREDENTIAL_LAUNCH
from shared.definitions.surface import SurfaceDimension
from shared.definitions.toolbox import RunStatus, ToolRunRead
from shared.definitions.tripwires import (
    FireOn,
    OutcomeStatus,
    ScopeKind,
    Trigger,
)
from shared.definitions.watch import WatchHostState, WatchItem, WatchStatus
from shared.enums.scan import Intensity
from shared.enums.scan_context import AuthType
from shared.models.bounty_program import BountyProgram
from shared.models.instance_settings import InstanceSettings
from shared.models.investigate import Investigation
from shared.models.issue_tracker import IssueTracker, TrackedIssue
from shared.models.project_member import ProjectMember
from shared.models.scan import Scan
from shared.models.scan_context import ScanContext
from shared.models.scan_engine import ScanEngine
from shared.models.scan_schedule import ScanSchedule
from shared.models.target import Target
from shared.models.tripwire import (
    FiredRow,
    Outcome,
    ScanAction,
    Tripwire,
    TripwireRun,
)
from shared.models.user import User
from shared.models.watch import ProgramWatch, StreamStatus, WatchHost
from shared.services import investigate, new_checks, watch_sync
from shared.services.issue_trackers import seal_config
from shared.services.issue_tracking import sync
from shared.services.project_access import EVERY_PROJECT
from shared.services.scan_factory import ScanFactoryError, build_scan_for_target_sync
from shared.services.tripwires import actions
from shared.utils.datetime import utc_now
from toolbox import registry, runner
from toolbox.base import ToolError

pytestmark = pytest.mark.api


def _without(*features: Feature) -> list[Feature]:
    return [f for f in DEFAULT_FEATURES if f not in features]


# ---------- schedules ----------


async def test_a_schedule_whose_creator_lost_scanning_stops_firing(estate):
    creator = await estate.member(features=_without(Feature.SCANS))
    holder = await estate.member()
    target_id = await estate.target("example.com")
    engine = ScanEngine(project_id=estate.project_id, created_by=holder.id, name="e")
    estate.session.add(engine)
    await estate.session.flush()

    def fire(user_id):
        return lambda session: build_scan_for_target_sync(
            session,
            project_id=estate.project_id,
            target_id=target_id,
            engine_id=engine.id,
            context_id=None,
            created_by=user_id,
        )

    with pytest.raises(ScanFactoryError) as refused:
        await estate.session.run_sync(fire(creator.id))
    assert str(refused.value) == (
        "Scanning is not granted to the schedule creator. "
        "Grant Scanning or create the schedule again."
    )
    assert (await estate.session.run_sync(fire(holder.id))).created_by == holder.id


# ---------- tripwire scan action ----------


async def _fired(estate, now, owner: uuid.UUID | None, *, context=None):
    basis = await estate.scan("example.com", "census", at=now)
    scan = await estate.session.get(Scan, basis)
    if context is not None:
        scan.context_id = context.id
    tripwire = Tripwire(
        project_id=estate.project_id,
        name="New web assets",
        dimension=SurfaceDimension.WEB_ASSETS.value,
        query="status:200",
        trigger=Trigger.SCAN_SETTLED.value,
        fire_on=FireOn.APPEARS.value,
        scope_kind=ScopeKind.ALL.value,
        scope_ids=[],
        actions=[
            {"kind": "scan", "stages": ["http_probe"], "intensity": None},
            {"kind": "notify", "channel_ids": []},
        ],
        created_by=owner,
    )
    estate.session.add(tripwire)
    await estate.session.flush()
    run = TripwireRun(
        tripwire_id=tripwire.id,
        project_id=estate.project_id,
        target_id=scan.target_id,
        scan_id=scan.id,
    )
    return tripwire, run, scan


def _start(tripwire, run, scan):
    seeds = [{"kind": "host", "value": "www.example.com"}]
    action = ScanAction(stages=["http_probe"])
    return lambda s: actions.start_run(s, tripwire, run, scan, seeds, action)


async def test_a_tripwire_with_no_owner_skips_its_scan(estate, now, flush_only):
    tripwire, run, scan = await _fired(estate, now, None)
    outcome = await estate.session.run_sync(_start(tripwire, run, scan))
    assert (outcome.status, outcome.detail) == (
        OutcomeStatus.SKIPPED.value,
        "Tripwire has no owner. Save it again to start scans.",
    )


async def test_a_tripwire_owner_without_scanning_skips_the_scan_and_still_notifies(
    estate, now, flush_only, monkeypatch
):
    owner = await estate.member(features=_without(Feature.SCANS))
    tripwire, run, scan = await _fired(estate, now, owner.id)
    sent: list[str] = []

    def record(*_args, **_kwargs):
        sent.append("notify")
        return Outcome(kind="notify", status=OutcomeStatus.DONE.value)

    monkeypatch.setattr(actions, "notify", record)
    rows = [
        FiredRow(key="www.example.com", label="www.example.com", seed="www.example.com")
    ]
    outcomes = await estate.session.run_sync(
        lambda s: actions.run_actions(s, tripwire, run, scan, rows)
    )
    assert [(o.kind, o.status, o.detail) for o in outcomes] == [
        (
            "scan",
            OutcomeStatus.SKIPPED.value,
            "Scanning is not granted to the tripwire owner.",
        ),
        ("notify", OutcomeStatus.DONE.value, ""),
    ]
    assert sent == ["notify"]


async def test_a_tripwire_owner_outside_the_project_skips_its_scan(
    estate, now, flush_only
):
    owner = await estate.member()
    await estate.session.execute(
        delete(ProjectMember).where(ProjectMember.user_id == owner.id)
    )
    tripwire, run, scan = await _fired(estate, now, owner.id)
    outcome = await estate.session.run_sync(_start(tripwire, run, scan))
    assert outcome.detail == sentence(NO_PROJECT_ACCESS, actions.TRIPWIRE_OWNER)
    assert outcome.detail == "The tripwire owner has no access to this project."


async def test_a_tripwire_owner_cannot_launch_another_members_credentials(
    estate, now, flush_only
):
    owner = await estate.member()
    other = await estate.member()
    context = ScanContext(
        project_id=estate.project_id,
        created_by=other.id,
        name="prod session",
        auth_type=AuthType.BEARER.value,
        auth={"auth_type": AuthType.BEARER.value, "bearer_token": "tok-123"},
    )
    estate.session.add(context)
    await estate.session.flush()
    tripwire, run, scan = await _fired(estate, now, owner.id, context=context)
    outcome = await estate.session.run_sync(_start(tripwire, run, scan))
    assert (outcome.status, outcome.detail) == (
        OutcomeStatus.SKIPPED.value,
        CREDENTIAL_LAUNCH.format(noun=CONTEXT_NOUN, name="prod session"),
    )


async def test_a_tripwire_scan_runs_as_the_tripwire_owner(
    estate, now, flush_only, monkeypatch
):
    owner = await estate.member()
    tripwire, run, scan = await _fired(estate, now, owner.id)
    monkeypatch.setattr(actions, "dispatch_scan_run", lambda *_a: None)
    outcome = await estate.session.run_sync(_start(tripwire, run, scan))
    assert outcome.status == OutcomeStatus.DONE.value
    started = await estate.session.get(Scan, outcome.scan_id)
    assert started.created_by == owner.id
    assert scan.created_by == estate.user_id


# ---------- new checks follow-ups ----------


async def _following(estate, now, by: uuid.UUID | None) -> tuple[Target, Scan]:
    sid = await estate.scan("example.com", "census", at=now)
    await estate.activity("census", {"http_probe": "success"}, at=now)
    target = await estate.session.get(Target, estate.targets["example.com"])
    target.new_checks = True
    target.new_checks_by = by
    await estate.session.flush()
    return target, await estate.session.get(Scan, sid)


async def test_a_follow_up_whose_owner_lost_scanning_is_refused_and_keeps_its_watermark(
    estate, now, flush_only
):
    owner = await estate.member(features=_without(Feature.SCANS))
    target, covering = await _following(estate, now, owner.id)
    result = new_checks.SweepResult()
    start = now - timedelta(days=1)
    await estate.session.run_sync(
        lambda s: new_checks._follow(
            s, result, target, covering, [("cve-x", now)], start, now
        )
    )
    assert (result.refused, result.refused_targets, result.started) == (
        1,
        ["example.com"],
        0,
    )
    assert target.new_checks_swept_at is None
    refused = await estate.session.run_sync(
        lambda s: new_checks.owner_refusal(s, target, covering)
    )
    assert refused == (
        "Scanning is not granted to the account that enabled new template scans."
    )


async def test_a_follow_up_runs_as_the_account_that_switched_it_on(estate, now):
    owner = await estate.member()
    target, covering = await _following(estate, now, owner.id)
    assert new_checks.owner_of(target, covering) == owner.id
    assert (
        await estate.session.run_sync(
            lambda s: new_checks.owner_refusal(s, target, covering)
        )
        is None
    )
    await estate.session.execute(
        delete(ProjectMember).where(ProjectMember.user_id == owner.id)
    )
    assert (
        await estate.session.run_sync(
            lambda s: new_checks.owner_refusal(s, target, covering)
        )
        == "The account that enabled new template scans has no access to this project."
    )


async def test_a_follow_up_with_no_recorded_owner_runs_as_the_covering_run(estate, now):
    target, covering = await _following(estate, now, None)
    assert new_checks.owner_of(target, covering) == estate.user_id
    assert (
        await estate.session.run_sync(
            lambda s: new_checks.owner_refusal(s, target, covering)
        )
        is None
    )


async def test_the_monitoring_cell_names_why_follow_ups_stopped(estate):
    owner = await estate.member(features=_without(Feature.SCANS))
    target_id = await estate.target("example.com")
    target = await estate.session.get(Target, target_id)
    target.follow_new_checks(True, owner.id)
    await estate.session.flush()
    service = TargetSummaryService(estate.session)

    summary = await service.summary(target_id, estate.project_id, EVERY_PROJECT)
    assert summary.new_checks_refused == (
        "Scanning is not granted to the account that enabled new template scans."
    )

    owner.features = [*owner.features, Feature.SCANS.value]
    await estate.session.flush()
    summary = await service.summary(target_id, estate.project_id, EVERY_PROJECT)
    assert summary.new_checks_refused is None

    target.follow_new_checks(False, owner.id)
    await estate.session.flush()
    summary = await service.summary(target_id, estate.project_id, EVERY_PROJECT)
    assert summary.new_checks_refused is None


# ---------- program watches ----------


async def _watch(estate, owner: uuid.UUID) -> ProgramWatch:
    program = BountyProgram(
        platform="hackerone",
        handle=f"acme-{uuid.uuid4().hex[:8]}",
        name="Acme",
        program_state="public",
        submission_state="open",
    )
    estate.session.add(program)
    await estate.session.flush()
    watch = ProgramWatch(
        project_id=estate.project_id,
        program_id=program.id,
        status=WatchStatus.ACTIVE.value,
        cadence="off",
        created_by=owner,
        watch_items=[
            WatchItem(
                item=".acme.test", target_value="acme.test", scope_id="s"
            ).to_dict()
        ],
        notify_in_app=False,
    )
    estate.session.add(watch)
    await estate.session.flush()
    return watch


async def test_a_watch_schedule_needs_its_owner_to_hold_bounty_hub(estate):
    owner = await estate.member()
    watch = await _watch(estate, owner.id)
    target_id = await estate.target("acme.test")
    engine = ScanEngine(project_id=estate.project_id, created_by=owner.id, name="w")
    estate.session.add(engine)
    await estate.session.flush()
    schedule = ScanSchedule(
        project_id=estate.project_id,
        name="Watch",
        target_ids=[str(target_id)],
        engine_id=engine.id,
        engine_name=engine.name,
        schedule_type="interval",
        created_by=owner.id,
    )
    estate.session.add(schedule)
    await estate.session.flush()
    watch.schedule_id = schedule.id
    await estate.session.flush()

    def fire(session):
        return build_scan_for_target_sync(
            session,
            project_id=estate.project_id,
            target_id=target_id,
            engine_id=engine.id,
            context_id=None,
            created_by=owner.id,
            schedule_id=watch.schedule_id,
        )

    with pytest.raises(ScanFactoryError, match="Bounty Hub is not granted"):
        await estate.session.run_sync(fire)
    owner.features = [*owner.features, Feature.BOUNTY_HUB.value]
    await estate.session.flush()
    assert (await estate.session.run_sync(fire)).id is not None


async def test_a_watch_whose_owner_lacks_bounty_hub_is_not_watched(estate, flush_only):
    owner = await estate.member()
    watch = await _watch(estate, owner.id)

    active = await estate.session.run_sync(watch_sync.active_watches)
    assert watch.id not in {w.id for w in active}
    assert await estate.session.run_sync(watch_sync.mark_refused) >= 1
    assert watch.last_error == "Bounty Hub is not granted to the watch owner."

    owner.features = [*owner.features, Feature.BOUNTY_HUB.value]
    await estate.session.flush()
    active = await estate.session.run_sync(watch_sync.active_watches)
    assert watch.id in {w.id for w in active}
    await estate.session.run_sync(watch_sync.mark_refused)
    assert watch.last_error is None


async def test_the_stream_counts_no_name_of_a_refused_watch(estate, now, monkeypatch):
    owner = await estate.member()
    watch = await _watch(estate, owner.id)

    async def supervisor():
        return StreamStatus(running=True, reachable=True, items=1, started_at=now)

    monkeypatch.setattr(WatchService, "stream_status", staticmethod(supervisor))
    access = frozenset({estate.project_id})
    seen = await WatchService(estate.session).stream_status_for(access)
    assert (seen.running, seen.items) == (False, 0)

    owner.features = [*owner.features, Feature.BOUNTY_HUB.value]
    await estate.session.flush()
    seen = await WatchService(estate.session).stream_status_for(access)
    assert (seen.running, seen.items) == (True, 1)
    assert watch.id in {
        w.id for w in await estate.session.run_sync(watch_sync.active_watches)
    }


async def _placed(estate, owner: User) -> tuple[ProgramWatch, WatchHost]:
    watch = await _watch(estate, owner.id)
    watch.probe_on_resolve = True
    watch.intensity = Intensity.NORMAL.value
    target_id = await estate.target("acme.test")
    host = WatchHost(
        watch_id=watch.id,
        project_id=estate.project_id,
        target_id=target_id,
        name="www.acme.test",
        state=WatchHostState.NEW.value,
        resolved_ips=["203.0.113.7"],
    )
    estate.session.add(host)
    await estate.session.flush()
    return watch, host


async def test_a_watch_owner_without_scanning_alerts_and_is_never_probed(
    estate, flush_only, monkeypatch
):
    owner = await estate.member(features=[*_without(Feature.SCANS), Feature.BOUNTY_HUB])
    watch, host = await _placed(estate, owner)
    program = await estate.session.get(BountyProgram, watch.program_id)
    target = await estate.session.get(Target, host.target_id)
    alerted: list[str] = []

    def never(*_a, **_k):
        msg = "a refused watch owner reached the probe"
        raise AssertionError(msg)

    def alert(_session, *, watch, program, host):
        alerted.append(host.name)

    monkeypatch.setattr(watch_sync, "dispatch_probe", never)
    monkeypatch.setattr(watch_sync, "alert_without_probe", alert)
    state = await estate.session.run_sync(
        lambda s: watch_sync.probe_or_alert(
            s, watch=watch, program=program, target=target, host=host
        )
    )
    assert (state, host.reason) == (
        WatchHostState.QUIET.value,
        "Scanning is not granted to the watch owner.",
    )
    assert alerted == ["www.acme.test"]


async def test_a_watch_owner_with_scanning_is_probed(estate, flush_only, monkeypatch):
    owner = await estate.member(features=[*DEFAULT_FEATURES, Feature.BOUNTY_HUB])
    watch, host = await _placed(estate, owner)
    program = await estate.session.get(BountyProgram, watch.program_id)
    target = await estate.session.get(Target, host.target_id)
    probed: list[str] = []

    def probe(_session, *, watch, target, host):
        probed.append(host.name)

    monkeypatch.setattr(watch_sync, "dispatch_probe", probe)
    await estate.session.run_sync(
        lambda s: watch_sync.probe_or_alert(
            s, watch=watch, program=program, target=target, host=host
        )
    )
    assert probed == ["www.acme.test"]
    assert host.state == WatchHostState.NEW.value


# ---------- toolbox ----------


def _queued(tool: str) -> ToolRunRead:
    return ToolRunRead(
        id=uuid.uuid4().hex,
        tool=tool,
        title=tool,
        label=tool,
        status=RunStatus.RUNNING.value,
        queued_at=utc_now().isoformat(),
    )


async def test_a_queued_tool_run_is_refused_without_its_features(estate, monkeypatch):
    touching = next(s for s in registry.registry().values() if s.touches_target)
    no_toolbox = await estate.member(features=_without(Feature.TOOLBOX))
    no_scans = await estate.member(features=_without(Feature.SCANS))
    holder = await estate.member()

    def reached(*_a):
        msg = "reached the tool"
        raise ToolError(msg)

    monkeypatch.setattr(runner, "validate", reached)

    async def run_as(user: User) -> ToolRunRead:
        record = _queued(touching.name)
        return await estate.session.run_sync(
            lambda s: runner.run_queued(
                s,
                record,
                touching,
                user_id=user.id,
                project_id=estate.project_id,
                payload={},
            )
        )

    refused = await run_as(no_toolbox)
    assert (refused.status, refused.error) == (
        RunStatus.FAILED.value,
        "Toolbox is not granted to this account.",
    )
    refused = await run_as(no_scans)
    assert refused.error == "Scanning is not granted to this account."
    assert (await run_as(holder)).error == "reached the tool"


# ---------- known-exploited replay ----------


async def test_a_kev_replay_is_skipped_without_ai_or_scanning(
    estate, now, flush_only, monkeypatch
):
    estate.session.add(InstanceSettings(investigate_replay_kev=True))
    sid = await estate.scan("example.com", "census", at=now)
    await estate.vulns("census", [("cve-2021-44228", "critical")], at=now, kev=True)
    scan = await estate.session.get(Scan, sid)
    tried: list[str] = []

    def replay(_session, _scan, finding, _oast):
        tried.append(finding.fingerprint)
        return False

    monkeypatch.setattr(investigate, "_rule_replay", replay)

    async def replay_as(features: list[Feature]) -> str | None:
        creator = await estate.member(features=features)
        scan.created_by = creator.id
        await estate.session.flush()
        assert (
            await estate.session.run_sync(
                lambda s: investigate.replay_known_exploited(s, scan)
            )
            == 0
        )
        return await estate.session.run_sync(
            lambda s: investigate.replay_refusal(s, scan)
        )

    assert await replay_as(_without()) == (
        "AI is not granted to the account that started the run."
    )
    assert await replay_as([*_without(Feature.SCANS), Feature.AI]) == (
        "Scanning is not granted to the account that started the run."
    )
    assert tried == []
    assert await replay_as([*DEFAULT_FEATURES, Feature.AI]) is None
    assert tried == ["cve-2021-44228"]
    assert (
        await estate.session.scalar(
            select(Investigation.id).where(Investigation.scan_id == sid)
        )
        is None
    )


# ---------- issue filing ----------


async def _pending_issue(estate, filer: uuid.UUID, state: str) -> TrackedIssue:
    target_id = await estate.target("example.com")
    tracker = IssueTracker(
        name="Security Jira",
        kind=TrackerKind.JIRA_CLOUD.value,
        url="https://acme.atlassian.net",
        config_encrypted=seal_config({"email": "a@acme.com", "token": "tok"}),
        destination="SEC",
    )
    estate.session.add(tracker)
    await estate.session.flush()
    issue = TrackedIssue(
        tracker_id=tracker.id,
        project_id=estate.project_id,
        target_id=target_id,
        template_id="cve-x",
        severity="high",
        destination="SEC",
        title="cve-x on example.com",
        state=state,
        created_by=filer,
    )
    estate.session.add(issue)
    await estate.session.flush()
    return issue


async def test_an_issue_whose_filer_lost_issue_filing_is_not_filed(
    estate, flush_only, monkeypatch
):
    filer = await estate.member(features=_without(Feature.ISSUES))
    issue = await _pending_issue(estate, filer.id, FilingState.PENDING.value)
    tracker = await estate.session.get(IssueTracker, issue.tracker_id)

    def never(*_a, **_k):
        msg = "a refused filing reached the tracker"
        raise AssertionError(msg)

    monkeypatch.setattr(sync, "_create", never)
    outcome = await estate.session.run_sync(
        lambda s: sync._file_claimed(s, issue, tracker, sync._Clients())
    )
    assert outcome == sync.FAILED
    assert (issue.state, issue.error) == (
        FilingState.FAILED.value,
        "Issue filing is not granted to the account that filed it.",
    )


async def test_a_retry_files_as_the_account_that_retried(
    estate, flush_only, monkeypatch
):
    filer = await estate.member(features=_without(Feature.ISSUES))
    retrier = await estate.member()
    issue = await _pending_issue(estate, filer.id, FilingState.FAILED.value)
    monkeypatch.setattr(issue_tracking, "dispatch_issue_filing", lambda _ids: None)

    async def bump(_targets):
        return None

    monkeypatch.setattr(issue_tracking.lead_cache, "bump", bump)
    service = IssueFilingService(estate.session, access=EVERY_PROJECT)
    read = await service.retry(issue.id, retrier.id)
    assert read.state == FilingState.PENDING.value
    assert issue.created_by == retrier.id
