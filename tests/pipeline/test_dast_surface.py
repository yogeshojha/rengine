from __future__ import annotations

import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from shared.definitions.default_engine import VULNERABILITY_STAGE
from shared.definitions.intensity import Transport
from shared.definitions.oast import OAST_COVERAGE_GROUP, OastConfig, OastMode
from shared.definitions.scan_surface import BUDGET_STOP_NOTE, Tier
from shared.definitions.vulnerabilities import CoverageStatus
from shared.enums.scan import Intensity
from shared.services.scan_resolve import merge_engine_context
from shared.services.scan_surface import SurfaceItem, SurfacePlan, by_origin
from shared.services.scan_surface.requests import _better, _rewrite
from stages.dast_scan import stage as dast_stage
from stages.dast_scan.config import DastScanConfig
from stages.dast_scan.scanners import nuclei as dast_nuclei
from stages.dast_scan.scanners import scanners
from stages.dast_scan.scanners.nuclei import FUZZ_PARAM_FREQUENCY, NucleiDastScanner
from stages.registry import execution_plan, stage_by_name
from stages.vulnerability_scan.scanners.base import (
    Coverage,
    ScannerContext,
    ScannerResult,
)
from stages.vulnerability_scan.scanners.nuclei import Job, _Seen, _Templates

pytestmark = pytest.mark.pipeline


def _before(steps: list[tuple[str, ...]]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    settled: set[str] = set()
    for step in steps:
        for name in step:
            out[name] = set(settled)
        settled |= set(step)
    return out


def _item(value: str, asset: uuid.UUID, cls: str = "request", rank: float = 1.0):
    return SurfaceItem(
        id=uuid.uuid4(), class_=cls, value=value, asset_id=asset, rank=rank
    )


def _scanner(**cfg) -> NucleiDastScanner:
    ctx = ScannerContext(
        session=None,
        scan_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        cfg=DastScanConfig(**cfg),
        transport=Transport(tool="nuclei", rate=150, threads=25, timeout=10, retries=1),
        resolved=None,
        net=None,
        surface=SurfacePlan(),
        selection=None,
    )
    return NucleiDastScanner(ctx)


def test_the_fuzzing_stage_runs_after_the_probe_and_the_scanner():
    spec = stage_by_name()["dast_scan"]
    before = _before(execution_plan())["dast_scan"]

    assert "endpoints" in spec.consumes
    assert "endpoint_probe" in before
    assert "vulnerability_scan" in before
    assert DastScanConfig().enabled is False


def test_the_fuzzers_are_discovered_by_module():
    assert "nuclei" in scanners()


def test_a_request_is_rewritten_onto_its_origin():
    assert (
        _rewrite("https://rep.example", "https://member.example:443/a/b?id=1&x=2")
        == "https://rep.example/a/b?id=1&x=2"
    )
    assert _rewrite("http://rep.example:8080", "http://m.example:8080/") == (
        "http://rep.example:8080/"
    )


def test_the_answering_richer_shorter_endpoint_represents_its_parameter_set():
    ok = SimpleNamespace(status_code=200, variants=3, url="https://a/x?id=1")
    long = SimpleNamespace(status_code=200, variants=3, url="https://a/x?id=1&utm=z")
    dead = SimpleNamespace(status_code=500, variants=9, url="https://a/x?id=2")
    assert _better(ok, None)
    assert _better(ok, long)
    assert not _better(long, ok)
    assert _better(ok, dead)


def test_items_are_grouped_per_origin_in_rank_order():
    a, b = uuid.uuid4(), uuid.uuid4()
    items = [
        _item("https://b/1", b, rank=1),
        _item("https://a/1", a, rank=5),
        _item("https://b/2", b, rank=1),
    ]
    groups = by_origin(items)
    assert [len(g) for g in groups] == [1, 2]
    assert groups[0][0].value == "https://a/1"


def test_the_schedule_fuzzes_requests_and_probes_directories(monkeypatch):
    scanner = _scanner(waf_rate_divisor=1, directories=True)
    origin = uuid.uuid4()
    plan = SurfacePlan(
        requests=[_item(f"https://a/p?id={i}", origin) for i in range(3)],
        bases=[_item("https://a/app/", origin, cls="base")],
    )
    fuzz_rows = [
        SimpleNamespace(
            id="f1",
            template_id="sqli",
            tags=["dast"],
            protocol="http",
            paths=[],
            simple=False,
            requests=1,
        )
    ]
    exposure_rows = [
        SimpleNamespace(
            id="e1",
            template_id="env",
            tags=["exposure"],
            protocol="http",
            paths=["{{BaseURL}}/.env"],
            simple=True,
            requests=1,
        )
    ]
    fuzz = _Templates(rows=fuzz_rows, paths={"f1": "/t/dast/sqli.yaml"})
    exposure = _Templates(rows=exposure_rows, paths={"e1": "/t/env.yaml"})

    lanes = scanner._schedule_requests(plan, fuzz, exposure)

    jobs = lanes["Standard rate"]
    assert [j.tier for j in jobs] == [Tier.DAST.value, Tier.BASES.value]
    assert jobs[0].dast is True
    assert jobs[0].templates == ["/t/dast/sqli.yaml"]
    assert len(jobs[0].items) == 3
    assert jobs[1].dast is False
    assert jobs[1].targets == ["https://a/app/"]


def test_a_fuzzing_finding_replays_the_same_request_on_each_equivalent():
    scanner = _scanner()
    member = SurfaceItem(id=uuid.uuid4(), class_="root", value="https://m.example")
    plan = SurfacePlan(equivalents={"https://rep.example": [member]})
    targets = scanner._replay_targets(
        plan, "https://rep.example", "https://rep.example/search?q=1"
    )

    assert targets == [(member, "https://m.example/search?q=1")]


def test_a_fuzzing_job_passes_dast_and_the_parameter_patience():
    scanner = _scanner()
    scanner.ctx.net = SimpleNamespace(proxy_url=None, headers={})
    scanner.ctx.resolved = SimpleNamespace(
        follow_redirects=None, tool_args=lambda _t: [], excluded_subdomains=[]
    )
    job = Job(
        tier=Tier.DAST.value,
        lane="Standard rate",
        batch=1,
        items=[],
        templates=[],
        rate=5,
        dast=True,
    )
    options = scanner._options(job, Path("t.txt"), None)

    assert options.dast is True
    assert options.fuzz_param_frequency == FUZZ_PARAM_FREQUENCY


# ---------- out-of-band checks ----------


def _check(row_id: str, *, callback: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        id=row_id,
        template_id=row_id,
        tags=["dast"],
        needs_oast=callback,
        protocol="http",
        paths=[],
        simple=False,
        requests=1,
        origin="official",
    )


def _heard(scanner: NucleiDastScanner) -> NucleiDastScanner:
    scanner._oast = OastConfig(
        mode=OastMode.SELF_HOSTED.value, server="oast.example.com", wait_seconds=300
    )
    return scanner


def _fuzz_run(
    monkeypatch, scanner: NucleiDastScanner, rows: list, surface=None
) -> tuple:
    origin = uuid.uuid4()
    scanner.ctx.surface = surface or SurfacePlan(
        requests=[_item(f"https://a/p?id={i}", origin) for i in range(2)]
    )
    scanner.ctx.deadline = time.monotonic() + 600
    scheduled: dict = {}

    def run_lanes(self, lanes, library, result, **_kw):
        scheduled.update(lanes)

    monkeypatch.setattr(NucleiDastScanner, "availability", lambda _self: (True, None))
    monkeypatch.setattr(dast_nuclei, "dast_templates", lambda *_a: rows)
    monkeypatch.setattr(dast_nuclei, "exposure_templates", lambda *_a: [])
    monkeypatch.setattr(
        dast_nuclei,
        "_resolve",
        lambda found: _Templates(
            rows=list(found), paths={r.id: f"/t/{r.id}.yaml" for r in found}
        ),
    )
    monkeypatch.setattr(NucleiDastScanner, "_run_lanes", run_lanes)
    monkeypatch.setattr(NucleiDastScanner, "_replay", lambda *_a, **_kw: None)
    return scanner.run(), [job for jobs in scheduled.values() for job in jobs]


def test_a_callback_check_is_not_sent_without_a_listener(monkeypatch):
    result, jobs = _fuzz_run(
        monkeypatch, _scanner(), [_check("sqli"), _check("ssrf", callback=True)]
    )

    assert [job.templates for job in jobs] == [["/t/sqli.yaml"]]
    assert not any(job.oast for job in jobs)
    (unheard,) = [row for row in result.coverage if row.group == OAST_COVERAGE_GROUP]
    assert (unheard.status, unheard.templates_selected) == ("skipped", 1)


def test_a_selection_of_callback_checks_alone_is_skipped(monkeypatch):
    result, jobs = _fuzz_run(monkeypatch, _scanner(), [_check("ssrf", callback=True)])

    assert jobs == []
    (row,) = result.coverage
    assert row.status == "skipped"
    assert row.error.startswith("Every check in the selection needs a callback.")


def test_a_callback_check_is_not_dropped_for_a_reason_it_does_not_cause(monkeypatch):
    origin = uuid.uuid4()
    result, jobs = _fuzz_run(
        monkeypatch,
        _scanner(directories=True),
        [_check("sqli"), _check("ssrf", callback=True)],
        SurfacePlan(bases=[_item("https://a/app/", origin, cls="base")]),
    )

    assert jobs == []
    (row,) = result.coverage
    assert row.error == "No fuzzing check applies to what this scan found."


def test_callback_checks_wait_once_per_lane_in_their_own_tier(monkeypatch):
    scanner = _heard(_scanner())
    origin = uuid.uuid4()
    surface = SurfacePlan(
        requests=[_item(f"https://a/p?id={i}", origin) for i in range(250)]
    )
    _result, jobs = _fuzz_run(
        monkeypatch,
        scanner,
        [_check("sqli"), _check("ssrf", callback=True)],
        surface,
    )

    plain = [job for job in jobs if job.tier == Tier.DAST.value]
    waiting = [job for job in jobs if job.tier == Tier.OAST.value]
    assert [len(job.items) for job in plain] == [100, 100, 50]
    assert all(job.templates == ["/t/sqli.yaml"] and not job.oast for job in plain)
    (job,) = waiting
    assert (job.templates, job.dast, job.oast) == (["/t/ssrf.yaml"], True, True)
    assert len(job.items) == 250
    assert jobs[-1] is job
    assert scanner._deadline == scanner.ctx.deadline
    scanner.ctx.net = SimpleNamespace(proxy_url=None, headers={})
    scanner.ctx.resolved = SimpleNamespace(
        follow_redirects=None, tool_args=lambda _t: []
    )
    assert scanner._options(job, Path("t.txt"), None).oast_wait_seconds == 300
    assert scanner._options(plain[0], Path("t.txt"), None).oast_wait_seconds == 0


def _vulnerability_scan(**stage) -> SimpleNamespace:
    return SimpleNamespace(
        stage=lambda name: stage if name == VULNERABILITY_STAGE else {},
        follow_redirects=None,
        tool_args=lambda _t: [],
    )


def test_fuzzing_follows_the_out_of_band_switch_of_the_scan(monkeypatch):
    scanner = _heard(_scanner())
    scanner.ctx.resolved = _vulnerability_scan(interactsh=False)
    result, jobs = _fuzz_run(
        monkeypatch, scanner, [_check("sqli"), _check("ssrf", callback=True)]
    )

    assert [job.templates for job in jobs] == [["/t/sqli.yaml"]]
    assert not any(job.oast for job in jobs)
    (unheard,) = [row for row in result.coverage if row.group == OAST_COVERAGE_GROUP]
    assert (unheard.status, unheard.templates_selected) == ("skipped", 1)
    assert unheard.error.endswith("Out-of-band testing is off for this scan.")
    scanner.ctx.net = SimpleNamespace(proxy_url=None, headers={})
    assert scanner._options(jobs[0], Path("t.txt"), None).interactsh is False


def test_fuzzing_sends_callback_checks_with_the_switch_on(monkeypatch):
    scanner = _heard(_scanner())
    scanner.ctx.resolved = _vulnerability_scan(interactsh=True)
    _result, jobs = _fuzz_run(
        monkeypatch, scanner, [_check("sqli"), _check("ssrf", callback=True)]
    )

    assert [job.templates for job in jobs if job.oast] == [["/t/ssrf.yaml"]]


def _resolved(stored: dict | None = None, overrides: dict | None = None):
    engine = SimpleNamespace(
        intensity=Intensity.NORMAL.value,
        global_headers=[],
        tool_options={},
        stages={
            VULNERABILITY_STAGE: {"enabled": False, **(stored or {})},
            "dast_scan": {"enabled": True},
        },
    )
    return merge_engine_context(
        engine, None, "example.com", "domain", overrides=overrides
    )


def test_fuzzing_reads_the_switch_of_a_vulnerability_scan_that_is_off():
    scanner = _heard(_scanner())

    scanner.ctx.resolved = _resolved()
    assert scanner._heard is True
    scanner.ctx.resolved = _resolved({"interactsh": False})
    assert scanner._heard is False
    scanner.ctx.resolved = _resolved(
        overrides={VULNERABILITY_STAGE: {"interactsh": False}}
    )
    assert scanner._heard is False


def test_a_fuzzing_callback_finding_is_replayed_with_the_wait(monkeypatch):
    scanner = _heard(_scanner())
    member = SurfaceItem(id=uuid.uuid4(), class_="root", value="https://m.example")
    plan = SurfacePlan(equivalents={"https://rep.example": [member]})
    library = _Templates(
        rows=[_check("ssrf", callback=True)], paths={"ssrf": "/t/ssrf.yaml"}
    )
    replayed: list[Job] = []

    def one(self, job, library, cap, store):
        replayed.append(job)
        return Coverage(group=job.lane, tier=job.tier, batch=job.batch)

    monkeypatch.setattr(NucleiDastScanner, "_one", one)
    scanner._fuzzing = {"/t/ssrf.yaml"}
    scanner._seen.append(
        _Seen(
            Tier.OAST.value,
            "/t/ssrf.yaml",
            "ssrf",
            "fp",
            "https://rep.example/fetch?u=1",
        )
    )
    scanner._replay(plan, library, ScannerResult())

    assert [(job.dast, job.oast) for job in replayed] == [(True, True)]


def _planned_items(origin: uuid.UUID) -> tuple[list[SurfaceItem], SurfaceItem]:
    requests = [_item(f"https://a/p?id={i}", origin) for i in range(3)]
    for item in requests:
        item.tiers_planned = [Tier.DAST.value]
    base = _item("https://a/app/", origin, cls="base")
    base.tiers_planned = [Tier.BASES.value]
    return requests, base


def _recording(scanner) -> list[tuple[set[uuid.UUID], list[str]]]:
    planned: list[tuple[set[uuid.UUID], list[str]]] = []
    scanner.ctx.on_plan = lambda ids, tiers: planned.append((set(ids), tiers))
    return planned


def _exposure(*, called: bool) -> _Templates:
    env = _check("env", callback=called)
    env.tags, env.paths = ["exposure"], ["{{BaseURL}}/.env"]
    return _Templates(rows=[env], paths={"env": "/t/env.yaml"})


def test_each_item_plans_the_tiers_of_the_jobs_that_carry_it():
    scanner = _scanner(waf_rate_divisor=1, directories=True)
    planned = _recording(scanner)
    requests, base = _planned_items(uuid.uuid4())
    fuzz = _Templates(
        rows=[_check("sqli"), _check("ssrf", callback=True)],
        paths={"sqli": "/t/sqli.yaml", "ssrf": "/t/ssrf.yaml"},
    )

    scanner._schedule_requests(
        SurfacePlan(requests=requests, bases=[base]), fuzz, _exposure(called=True)
    )

    assert planned == [
        ({item.id for item in requests}, [Tier.DAST.value, Tier.OAST.value]),
        ({base.id}, [Tier.OAST.value]),
    ]
    assert all(
        item.tiers_planned == [Tier.DAST.value, Tier.OAST.value] for item in requests
    )
    assert base.tiers_planned == [Tier.OAST.value]


def test_callback_fuzzing_checks_alone_plan_the_out_of_band_tier_alone():
    scanner = _scanner(waf_rate_divisor=1)
    planned = _recording(scanner)
    requests, _ = _planned_items(uuid.uuid4())
    fuzz = _Templates(
        rows=[_check("ssrf", callback=True)], paths={"ssrf": "/t/ssrf.yaml"}
    )

    lanes = scanner._schedule_requests(
        SurfacePlan(requests=requests), fuzz, _Templates(rows=[], paths={})
    )

    assert {job.tier for jobs in lanes.values() for job in jobs} == {Tier.OAST.value}
    assert planned == [({item.id for item in requests}, [Tier.OAST.value])]
    assert all(item.tiers_planned == [Tier.OAST.value] for item in requests)


def test_plain_jobs_leave_the_plan_as_written():
    scanner = _scanner(waf_rate_divisor=1, directories=True)
    planned = _recording(scanner)
    requests, base = _planned_items(uuid.uuid4())
    fuzz = _Templates(rows=[_check("sqli")], paths={"sqli": "/t/sqli.yaml"})

    scanner._schedule_requests(
        SurfacePlan(requests=requests, bases=[base]), fuzz, _exposure(called=False)
    )

    assert planned == []
    assert requests[0].tiers_planned == [Tier.DAST.value]
    assert base.tiers_planned == [Tier.BASES.value]


def test_a_batch_stopped_at_the_budget_marks_fuzzing_partial():
    stopped = Coverage(group="Standard rate", tier=Tier.OAST.value)
    stopped.status = CoverageStatus.PARTIAL.value
    stopped.error = BUDGET_STOP_NOTE
    dropped = Coverage(group="Standard rate", tier=Tier.DAST.value)
    dropped.status = CoverageStatus.PARTIAL.value
    dropped.error = "2 hosts skipped."

    assert dast_stage._budget_warnings([stopped]) == [
        "Fuzzing did not finish within the time budget."
    ]
    assert dast_stage._budget_warnings([dropped]) == []
