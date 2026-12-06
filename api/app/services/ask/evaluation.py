"""Ask scored against the triage a person recorded and the counts the grammar returns."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ai_ledger
from app.core.database import async_db_session, engine
from app.services.ask.estate import blocks, scope
from app.services.ask.estate import service as estate_service
from app.services.ask.estate.service import EstateService
from app.services.ask.service import AskService, Variant, availability, reply
from shared.definitions.ask import (
    ASK_PARTS,
    ESTATE_STARTERS,
    EVAL_DEFAULT_FINDINGS,
    EVAL_QUESTION,
    EVAL_STATES,
    RATE_PER_MINUTE,
    BlockKind,
    Decision,
    StreamEvent,
)
from shared.definitions.surface import SurfaceDimension
from shared.models.ask import (
    AnswerBlock,
    AskQuestion,
    AskThreadCreate,
    EstateQuestion,
    EstateThreadCreate,
)
from shared.models.user import User
from shared.models.vulnerability import Vulnerability, VulnerabilityTriage
from shared.services.ai import load_config_async
from shared.services.project_access import member_projects

FINDING = "finding"
ESTATE = "estate"
FULL = "full"
TITLE = "Evaluation"
NO_DECISION = Decision.NONE.value
NO_BLOCK = "no block"


@dataclass(frozen=True)
class FindingCase:
    target_id: uuid.UUID
    fingerprint: str
    scan_id: uuid.UUID
    template_id: str
    expected: str


@dataclass(frozen=True)
class EstateCase:
    key: str
    question: str
    dimension: str
    query: str
    expected: int


@dataclass
class Outcome:
    kind: str
    key: str
    variant: str
    expected: str
    got: str
    passed: bool
    detail: str = ""
    error: str | None = None
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None


@dataclass(frozen=True)
class Score:
    kind: str
    variant: str
    cases: int
    passed: int
    undecided: int
    errors: int

    @property
    def share(self) -> float:
        return self.passed / self.cases if self.cases else 0.0


def without(part: str) -> str:
    return f"without {part}"


def read_frame(chunk: str) -> tuple[str, dict]:
    head, _, data = chunk.partition("\n")
    return head.removeprefix("event: "), json.loads(data.removeprefix("data: "))


def _usage(frames: list[tuple[str, dict]]) -> dict:
    for event, data in frames:
        if event == StreamEvent.DONE.value:
            answer = data.get("answer") or {}
            return {
                "input_tokens": int(answer.get("input_tokens") or 0),
                "output_tokens": int(answer.get("output_tokens") or 0),
                "cost_usd": answer.get("cost_usd"),
            }
    return {}


def _error(frames: list[tuple[str, dict]]) -> str | None:
    for event, data in frames:
        if event == StreamEvent.ERROR.value:
            return str(data.get("message") or "")
    if not any(event == StreamEvent.DONE.value for event, _ in frames):
        return "No answer."
    return None


def decision(frames: list[tuple[str, dict]]) -> str:
    """The triage decision an answer ended on."""
    for event, data in frames:
        if event == StreamEvent.DONE.value:
            suggestion = (data.get("answer") or {}).get("suggestion") or {}
            return str(suggestion.get("decision") or NO_DECISION)
    return NO_DECISION


def judge_finding(
    case: FindingCase, variant: str, frames: list[tuple[str, dict]]
) -> Outcome:
    got = decision(frames)
    error = _error(frames)
    return Outcome(
        kind=FINDING,
        key=case.fingerprint,
        variant=variant,
        expected=case.expected,
        got=got,
        passed=error is None and got == case.expected,
        detail=case.template_id,
        error=error,
        **_usage(frames),
    )


def judge_estate(case: EstateCase, frames: list[tuple[str, dict]]) -> Outcome:
    shown = [
        (data.get("block") or {}, data.get("data") or {})
        for event, data in frames
        if event == StreamEvent.BLOCK.value
    ]
    rows = [
        (block, data)
        for block, data in shown
        if block.get("kind") == BlockKind.ROWS.value
        and block.get("dimension") == case.dimension
    ]
    exact = [pair for pair in rows if pair[1].get("total") == case.expected]
    block, data = (exact or rows or [({}, {})])[0]
    error = _error(frames)
    return Outcome(
        kind=ESTATE,
        key=case.key,
        variant=FULL,
        expected=str(case.expected),
        got=str(data["total"]) if data.get("total") is not None else NO_BLOCK,
        passed=error is None and bool(exact),
        detail=str(block.get("query") or ""),
        error=error,
        **_usage(frames),
    )


def summarise(outcomes: Iterable[Outcome]) -> list[Score]:
    groups: dict[tuple[str, str], list[Outcome]] = {}
    for outcome in outcomes:
        groups.setdefault((outcome.kind, outcome.variant), []).append(outcome)
    return [
        Score(
            kind=kind,
            variant=variant,
            cases=len(rows),
            passed=sum(1 for r in rows if r.passed),
            undecided=sum(
                1 for r in rows if not r.error and r.got in (NO_DECISION, NO_BLOCK)
            ),
            errors=sum(1 for r in rows if r.error),
        )
        for (kind, variant), rows in groups.items()
    ]


def confusion(outcomes: Iterable[Outcome], variant: str = FULL) -> dict[str, Counter]:
    """Decisions given per recorded state, for one variant."""
    table: dict[str, Counter] = {}
    for outcome in outcomes:
        if outcome.kind == FINDING and outcome.variant == variant and not outcome.error:
            table.setdefault(outcome.expected, Counter())[outcome.got] += 1
    return table


def balanced(rows: list[FindingCase], limit: int) -> list[FindingCase]:
    """Cases taken in turn from each recorded state."""
    by_state = {s: [r for r in rows if r.expected == s] for s in EVAL_STATES}
    out: list[FindingCase] = []
    while len(out) < limit and any(by_state.values()):
        for state in EVAL_STATES:
            if by_state[state] and len(out) < limit:
                out.append(by_state[state].pop(0))
    return out


class _Pace:
    def __init__(self, per_minute: int) -> None:
        self.gap = 60.0 / max(1, per_minute - 1)
        self.last = 0.0

    async def wait(self) -> None:
        delay = self.last + self.gap - time.monotonic()
        if self.last and delay > 0:
            await asyncio.sleep(delay)
        self.last = time.monotonic()


async def _frames(stream: AsyncIterator[str]) -> list[tuple[str, dict]]:
    return [read_frame(chunk) async for chunk in stream]


class Evaluation:
    def __init__(self, session: AsyncSession, user: User, project_id: uuid.UUID):
        self.session = session
        self.user = user
        self.user_id = user.id
        self.project_id = project_id
        self.pace = _Pace(RATE_PER_MINUTE)
        # a rollback expires an attached row
        if user in session:
            session.expunge(user)

    async def _drop(self, service: AskService | EstateService, thread_id) -> None:
        await self.session.rollback()
        access = await member_projects(self.session, self.user)
        await service.delete(self.user_id, thread_id, access)

    async def finding_cases(self, limit: int) -> list[FindingCase]:
        triaged = (
            await self.session.execute(
                select(VulnerabilityTriage)
                .where(
                    VulnerabilityTriage.project_id == self.project_id,
                    VulnerabilityTriage.state.in_(EVAL_STATES),
                )
                .order_by(VulnerabilityTriage.updated_at.desc())
                .limit(limit * 4)
            )
        ).scalars()
        cases: list[FindingCase] = []
        for row in triaged.all():
            scan_id = await self.session.scalar(
                select(Vulnerability.scan_id)
                .where(
                    Vulnerability.target_id == row.target_id,
                    Vulnerability.fingerprint == row.fingerprint,
                )
                .order_by(Vulnerability.discovered_at.desc())
                .limit(1)
            )
            if scan_id is not None:
                cases.append(
                    FindingCase(
                        target_id=row.target_id,
                        fingerprint=row.fingerprint,
                        scan_id=scan_id,
                        template_id=row.template_id,
                        expected=row.state,
                    )
                )
        return balanced(cases, limit)

    async def estate_cases(self) -> list[EstateCase]:
        resolved = await scope.resolve(self.session, self.project_id, None)
        cases: list[EstateCase] = []
        for starter in ESTATE_STARTERS:
            block = AnswerBlock(
                id="eval",
                kind=BlockKind.ROWS.value,
                dimension=starter.dimension,
                query=starter.query,
            )
            try:
                data = await blocks.rows(
                    self.session,
                    self.project_id,
                    resolved,
                    block,
                    limit=1,
                    extras=False,
                )
            except blocks.BlockError:
                await self.session.rollback()
                continue
            if data.total and not data.capped:
                cases.append(
                    EstateCase(
                        key=starter.key,
                        question=starter.question,
                        dimension=starter.dimension,
                        query=starter.query,
                        expected=data.total,
                    )
                )
        return cases

    async def ask_finding(self, case: FindingCase, part: str | None) -> Outcome:
        name = without(part) if part else FULL
        variant = Variant(
            without=frozenset({part} if part else ()), blind=True, tools=False
        )
        await self.pace.wait()
        started = time.monotonic()
        service = AskService(self.session)
        try:
            thread = await service.create(
                self.user_id,
                self.project_id,
                AskThreadCreate(
                    target_id=case.target_id,
                    dimension=SurfaceDimension.VULNERABILITIES.value,
                    asset_key=case.fingerprint,
                    title=TITLE,
                ),
            )
        except Exception as exc:
            await self.session.rollback()
            return _failed(FINDING, case.fingerprint, name, case.expected, exc)
        thread_id = thread.id
        try:
            frames = await _frames(
                reply(
                    self.session,
                    thread_id=thread_id,
                    user=self.user,
                    question=AskQuestion(text=EVAL_QUESTION, scan_id=case.scan_id),
                    variant=variant,
                )
            )
        finally:
            await self._drop(service, thread_id)
        outcome = judge_finding(case, name, frames)
        outcome.seconds = round(time.monotonic() - started, 1)
        return outcome

    async def ask_estate(self, case: EstateCase) -> Outcome:
        await self.pace.wait()
        started = time.monotonic()
        service = EstateService(self.session)
        try:
            thread = await service.create(
                self.user_id, self.project_id, EstateThreadCreate(title=TITLE)
            )
        except Exception as exc:
            await self.session.rollback()
            return _failed(ESTATE, case.key, FULL, str(case.expected), exc)
        thread_id = thread.id
        try:
            frames = await _frames(
                estate_service.reply(
                    self.session,
                    thread_id=thread_id,
                    user=self.user,
                    question=EstateQuestion(text=case.question),
                )
            )
        finally:
            await self._drop(service, thread_id)
        outcome = judge_estate(case, frames)
        outcome.seconds = round(time.monotonic() - started, 1)
        return outcome


def _failed(
    kind: str, key: str, variant: str, expected: str, exc: Exception
) -> Outcome:
    detail = getattr(exc, "detail", None) or str(exc)
    return Outcome(
        kind=kind,
        key=key,
        variant=variant,
        expected=expected,
        got=NO_DECISION if kind == FINDING else NO_BLOCK,
        passed=False,
        error=str(detail),
    )


def _say(text: str = "") -> None:
    sys.stdout.write(f"{text}\n")


def report(model: str, outcomes: list[Outcome]) -> None:
    _say(f"Model: {model}")
    for score in summarise(outcomes):
        _say(
            f"{score.kind} · {score.variant}: {score.passed} of {score.cases} "
            f"({score.share:.0%}), {score.undecided} undecided, {score.errors} failed"
        )
    for state, given in confusion(outcomes).items():
        spread = ", ".join(f"{n} {got}" for got, n in given.most_common())
        _say(f"recorded {state}: {spread}")
    for o in outcomes:
        mark = "pass" if o.passed else "fail"
        note = f" · {o.error}" if o.error else ""
        _say(
            f"{mark} {o.kind} {o.key[:12]} [{o.variant}] expected {o.expected}, "
            f"got {o.got} · {o.seconds}s · {o.detail}{note}"
        )
    spent = sum(o.cost_usd or 0 for o in outcomes)
    tokens = sum(o.input_tokens + o.output_tokens for o in outcomes)
    _say(f"Tokens: {tokens:,}. Cost: ${spent:.4f}.")


async def _user(session: AsyncSession, username: str | None) -> User | None:
    query = select(User).where(User.is_active.is_(True))
    if username:
        query = query.where(User.username == username)
    else:
        query = query.where(User.is_superuser.is_(True)).order_by(User.created_at)
    return (await session.execute(query.limit(1))).scalars().first()


async def _stored() -> None:
    """Wait for the ledger rows this run queued."""
    await asyncio.sleep(0)
    queued = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    await asyncio.gather(*queued, return_exceptions=True)


async def run(args: argparse.Namespace) -> int:
    ai_ledger.install()
    async with async_db_session() as session:
        user = await _user(session, args.user)
        if user is None:
            _say("User not found.")
            return 2
        cfg = await load_config_async(session)
        if (reason := availability(cfg)) or cfg is None:
            _say(reason or "AI is switched off.")
            return 2
        evaluation = Evaluation(session, user, args.project)
        outcomes: list[Outcome] = []
        if not args.no_findings:
            cases = await evaluation.finding_cases(args.findings)
            _say(f"Findings with a recorded decision: {len(cases)}")
            for case in cases:
                for part in (None, *args.without):
                    outcomes.append(await evaluation.ask_finding(case, part))
        if not args.no_estate:
            asks = await evaluation.estate_cases()
            _say(f"Estate questions with rows: {len(asks)}")
            for ask in asks:
                outcomes.append(await evaluation.ask_estate(ask))
        report(f"{cfg.provider} {cfg.model}", outcomes)
        if args.json:
            Path(args.json).write_text(
                json.dumps(
                    {
                        "provider": cfg.provider,
                        "model": cfg.model,
                        "scores": [
                            {**asdict(s), "share": s.share} for s in summarise(outcomes)
                        ],
                        "outcomes": [asdict(o) for o in outcomes],
                    },
                    indent=2,
                    default=str,
                )
            )
    await _stored()
    await engine.dispose()
    return 0 if outcomes else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.services.ask.evaluation",
        description="Score Ask against recorded triage and the grammar's counts.",
    )
    parser.add_argument("--project", type=uuid.UUID, required=True, help="Project ID")
    parser.add_argument("--user", help="Username that asks. Default: an administrator")
    parser.add_argument(
        "--findings",
        type=int,
        default=EVAL_DEFAULT_FINDINGS,
        help="Triaged findings to ask about",
    )
    parser.add_argument(
        "--without",
        nargs="*",
        default=[],
        choices=ASK_PARTS,
        help="Also ask with each named part of the context removed",
    )
    parser.add_argument("--no-findings", action="store_true", help="Skip findings")
    parser.add_argument("--no-estate", action="store_true", help="Skip /ask")
    parser.add_argument("--json", help="Write every outcome to this file")
    return asyncio.run(run(parser.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
