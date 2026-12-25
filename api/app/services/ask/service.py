"""Ask threads and the streamed reply."""

from __future__ import annotations

import json
import secrets
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, NamedTuple

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import async_db_session
from app.services.ask import (
    asset_context,
    budget,
    check,
    citations,
    context,
    gather,
    precedent,
    software_context,
    starters,
    suggest,
    tools,
)
from app.services.ask.source import Source, extend
from app.services.ask.verdict import assess
from app.services.vulnerability import VulnerabilityService
from mcp import limits
from mcp.context import ToolContext
from mcp.result import UNTRUSTED_NOTE
from shared.definitions.ai import KEY_OPTIONAL_PROVIDERS, AITask
from shared.definitions.ask import (
    ASK_CLIENT,
    ASK_OFF_REASONS,
    MAX_ANSWER_CHARS,
    MAX_CALLS_PER_ROUND,
    MAX_THREADS_PER_FINDING,
    MAX_TITLE,
    MAX_TOOL_ROUNDS,
    QUESTIONS_PER_DAY,
    RATE_PER_MINUTE,
    VERDICT_LABELS,
    AskOffCode,
    AskPart,
    AskSubject,
    MessageRole,
    StreamEvent,
    TraceStatus,
)
from shared.definitions.features import Feature
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import VulnState
from shared.logging import get_logger
from shared.models.ask import (
    AskBrief,
    AskMessage,
    AskMessageRead,
    AskQuestion,
    AskThread,
    AskThreadCreate,
    AskThreadDetail,
    AskThreadRead,
    Fact,
    TraceStep,
)
from shared.models.software import SoftwareCve
from shared.models.subdomain import Subdomain
from shared.models.target import Target
from shared.models.user import User
from shared.models.vulnerability import Vulnerability, VulnerabilityRead
from shared.services.ai import AIError, ledger, load_config_async
from shared.services.ai.agent import CALL, DONE, RESULT, TEXT, AgentEvent, converse
from shared.services.ai.config import AIConfig
from shared.services.asset_query import QueryScope
from shared.services.features import holds, instance_mode, refusal
from shared.services.project_access import (
    ProjectSet,
    may_open,
    member_projects,
    project_clause,
)
from shared.utils.datetime import utc_now
from shared.utils.text import clip_line, strip_control

logger = get_logger(__name__)

FEATURE = "ask"
DEFAULT_TITLE = "New thread"
ASK_FAILED = "Ask did not complete. Check the api log."
NO_ANSWER = "The model returned no answer."
THREAD_NOT_FOUND = "Thread not found."


def off_code(cfg: AIConfig | None) -> str | None:
    if cfg is None or not cfg.enabled:
        return AskOffCode.SWITCHED_OFF.value
    if not cfg.provider:
        return AskOffCode.NO_PROVIDER.value
    if not cfg.api_key and cfg.provider not in KEY_OPTIONAL_PROVIDERS:
        return AskOffCode.NO_KEY.value
    if not cfg.available:
        return AskOffCode.UNSUPPORTED.value
    if not cfg.allows(FEATURE):
        return AskOffCode.FEATURE_OFF.value
    return None


def availability(cfg: AIConfig | None) -> str | None:
    code = off_code(cfg)
    return ASK_OFF_REASONS[code] if code else None


def _thread_read(row: AskThread) -> AskThreadRead:
    return AskThreadRead(
        id=row.id,
        target_id=row.target_id,
        dimension=row.dimension,
        asset_key=row.asset_key,
        title=row.title or DEFAULT_TITLE,
        message_count=row.message_count,
        cost_usd=row.cost_usd,
        created_at=row.created_at,
        last_at=row.last_at,
    )


def _message_read(row: AskMessage) -> AskMessageRead:
    return AskMessageRead.model_validate(row, from_attributes=True)


def _title(text: str) -> str:
    return clip_line(text, MAX_TITLE)


def _frame(event: StreamEvent, data: Any) -> str:
    return f"event: {event.value}\ndata: {json.dumps(data, default=str)}\n\n"


async def software_hit(
    session: AsyncSession, v: VulnerabilityRead
) -> SoftwareCve | None:
    if not v.cve_ids or not v.host:
        return None
    stmt = (
        select(SoftwareCve)
        .where(
            SoftwareCve.scan_id == v.scan_id,
            SoftwareCve.host == v.host,
            SoftwareCve.cve.in_(v.cve_ids),
        )
        .limit(1)
    )
    return (await session.execute(stmt)).scalars().first()


# what a blind reply leaves out with the finding's own state
BLIND_WITHOUT: frozenset[str] = frozenset({AskPart.INVESTIGATION.value})


@dataclass(frozen=True)
class Variant:
    """What one reply is built without."""

    without: frozenset[str] = frozenset()
    blind: bool = False
    tools: bool = True


@dataclass
class _Reviewed:
    software: SoftwareCve | None
    check: check.CheckDigest | None
    precedent: precedent.Precedent
    notes: list[str]
    sources: list[Source] = field(default_factory=list)


class _Key(NamedTuple):
    """A thread's identity as values."""

    id: uuid.UUID
    project_id: uuid.UUID
    target_id: uuid.UUID | None
    dimension: str
    asset_key: str


async def _sees_programs(session: AsyncSession, user: User | None) -> bool:
    if user is None:
        return False
    return holds(user, Feature.BOUNTY_HUB, await instance_mode(session))


async def _reviewed(
    session: AsyncSession,
    v: VulnerabilityRead,
    project_id: uuid.UUID,
    variant: Variant | None = None,
    *,
    brief: bool = False,
    programs: bool = False,
) -> _Reviewed:
    without = variant.without if variant else frozenset()
    wants_check = AskPart.CHECK.value not in without
    wants_precedent = AskPart.PRECEDENT.value not in without
    anchors = [(SurfaceDimension.VULNERABILITIES.value, v.fingerprint)]
    if v.host:
        anchors.append((SurfaceDimension.WEB_ASSETS.value, v.host))
    ask = gather.Ask(
        session, project_id, v.target_id, v.scan_id, without, brief, programs
    )
    sources = await gather.for_finding(ask, v)
    return _Reviewed(
        software=await software_hit(session, v),
        check=await check.load(session, v.template_id) if wants_check else None,
        precedent=await precedent.for_finding(
            session,
            project_id=project_id,
            target_id=v.target_id,
            template_id=v.template_id,
            fingerprint=v.fingerprint,
        )
        if wants_precedent
        else precedent.Precedent(),
        notes=await precedent.notes(session, v.target_id, anchors)
        if wants_precedent
        else [],
        sources=sources,
    )


class AskService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def threads(
        self,
        user_id: uuid.UUID,
        access: ProjectSet,
        target_id: uuid.UUID,
        dimension: str,
        asset_key: str,
    ) -> list[AskThreadRead]:
        stmt = (
            select(AskThread)
            .where(
                AskThread.user_id == user_id,
                project_clause(access, AskThread.project_id),
                AskThread.target_id == target_id,
                AskThread.dimension == dimension,
                AskThread.asset_key == asset_key,
            )
            .order_by(AskThread.last_at.desc())
        )
        rows = (await self.session.execute(stmt)).scalars().all()
        return [_thread_read(r) for r in rows]

    async def create(
        self, user_id: uuid.UUID, project_id: uuid.UUID, data: AskThreadCreate
    ) -> AskThreadRead:
        target = await self.session.get(Target, data.target_id)
        if target is None or target.project_id != project_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Target not found.")
        if not await _exists(
            self.session, data.dimension, data.target_id, data.asset_key
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND[data.dimension])
        # Two tabs can create the first thread at once, so lock an existing row
        # for this user before checking the cap and inserting.
        await self.session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )
        count = await self.session.scalar(
            select(func.count())
            .select_from(AskThread)
            .where(
                AskThread.user_id == user_id,
                AskThread.target_id == data.target_id,
                AskThread.dimension == data.dimension,
                AskThread.asset_key == data.asset_key,
            )
        )
        if (count or 0) >= MAX_THREADS_PER_FINDING:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Thread limit of {MAX_THREADS_PER_FINDING} reached. "
                "Delete a thread to start another.",
            )
        title = strip_control(data.title or "").strip()
        row = AskThread(
            project_id=project_id,
            target_id=data.target_id,
            user_id=user_id,
            dimension=data.dimension,
            asset_key=data.asset_key,
            title=_title(title) if title else None,
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return _thread_read(row)

    async def get(
        self, user_id: uuid.UUID, thread_id: uuid.UUID, access: ProjectSet
    ) -> AskThread | None:
        row = await self.session.get(AskThread, thread_id)
        if row is None or row.user_id != user_id:
            return None
        if not may_open(access, row.project_id):
            return None
        return row if row.subject == AskSubject.ASSET.value else None

    async def messages(self, thread_id: uuid.UUID) -> list[AskMessage]:
        stmt = (
            select(AskMessage)
            .where(AskMessage.thread_id == thread_id)
            .order_by(AskMessage.created_at, AskMessage.id)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def detail(
        self, user_id: uuid.UUID, thread_id: uuid.UUID, access: ProjectSet
    ) -> AskThreadDetail | None:
        row = await self.get(user_id, thread_id, access)
        if row is None:
            return None
        rows = await self.messages(thread_id)
        return AskThreadDetail(
            thread=_thread_read(row), messages=[_message_read(m) for m in rows]
        )

    async def delete_all(
        self,
        user_id: uuid.UUID,
        access: ProjectSet,
        target_id: uuid.UUID,
        dimension: str,
        asset_key: str,
    ) -> int:
        stmt = (
            delete(AskThread)
            .where(
                AskThread.user_id == user_id,
                project_clause(access, AskThread.project_id),
                AskThread.target_id == target_id,
                AskThread.dimension == dimension,
                AskThread.asset_key == asset_key,
            )
            .returning(AskThread.id)
        )
        gone = len((await self.session.execute(stmt)).scalars().all())
        await self.session.commit()
        return gone

    async def delete(
        self, user_id: uuid.UUID, thread_id: uuid.UUID, access: ProjectSet
    ) -> bool:
        row = await self.get(user_id, thread_id, access)
        if row is None:
            return False
        await self.session.delete(row)
        await self.session.commit()
        return True

    async def brief(
        self, scope: QueryScope, vuln_id: uuid.UUID, user: User | None = None
    ) -> AskBrief | None:
        v = await VulnerabilityService(self.session).get(scope, vuln_id)
        if v is None:
            return None
        project_id = await self.session.scalar(
            select(Vulnerability.project_id).where(Vulnerability.id == vuln_id)
        )
        held = await _reviewed(
            self.session,
            v,
            project_id,
            brief=True,
            programs=await _sees_programs(self.session, user),
        )
        verdict, facts = assess(
            v, software=held.software, check=held.check, precedent=held.precedent
        )
        asks = starters.for_finding(v, verdict=verdict, software=held.software)
        return await self._brief(verdict, extend(facts, held.sources), asks)

    async def brief_software(
        self, scan_id: uuid.UUID, fingerprint: str, project_id: uuid.UUID | None = None
    ) -> AskBrief | None:
        bundle = await software_context.load(self.session, scan_id, None, fingerprint)
        if bundle is None:
            return None
        if project_id is not None and bundle.row.project_id != project_id:
            return None
        verdict, facts = software_context.assess(bundle)
        asks = starters.for_software(bundle)
        ask = gather.Ask(
            self.session,
            bundle.row.project_id,
            bundle.row.target_id,
            scan_id,
            brief=True,
        )
        extend(facts, await gather.for_software(ask, bundle))
        return await self._brief(verdict, facts, asks)

    async def brief_asset(
        self,
        scan_id: uuid.UUID,
        name: str,
        project_id: uuid.UUID | None = None,
        user: User | None = None,
    ) -> AskBrief | None:
        query = select(Subdomain.target_id, Subdomain.project_id).where(
            Subdomain.scan_id == scan_id, Subdomain.name == name
        )
        if project_id is not None:
            query = query.where(Subdomain.project_id == project_id)
        row = (await self.session.execute(query.limit(1))).first()
        if row is None:
            return None
        ask = gather.Ask(
            self.session,
            row[1],
            row[0],
            scan_id,
            brief=True,
            programs=await _sees_programs(self.session, user),
        )
        early = await gather.asset_early(ask, name)
        bundle = await asset_context.load(self.session, scan_id, row[0], name)
        if bundle is None:
            return None
        verdict, facts = asset_context.assess(bundle)
        asks = starters.for_asset(bundle)
        extend(facts, await gather.for_asset(ask, bundle, early))
        return await self._brief(verdict, facts, asks)

    async def _brief(
        self, verdict: str, facts: list[Fact], asks: list[str]
    ) -> AskBrief:
        cfg = await load_config_async(self.session)
        reason = availability(cfg)
        model = cfg.model if cfg and reason is None else None
        return AskBrief(
            verdict=verdict,
            label=VERDICT_LABELS[verdict],
            facts=facts,
            available=reason is None,
            off_reason=reason,
            model=model,
            starters=asks,
        )


NOT_FOUND: dict[str, str] = {
    SurfaceDimension.VULNERABILITIES.value: "Finding not found.",
    SurfaceDimension.WEB_ASSETS.value: "Web asset not found.",
    SurfaceDimension.SOFTWARE.value: "Software CVE not found.",
}


async def _exists(
    session: AsyncSession, dimension: str, target_id: uuid.UUID, key: str
) -> bool:
    if dimension == SurfaceDimension.WEB_ASSETS.value:
        stmt = (
            select(Subdomain.id)
            .where(Subdomain.target_id == target_id, Subdomain.name == key)
            .limit(1)
        )
    elif dimension == SurfaceDimension.SOFTWARE.value:
        stmt = (
            select(SoftwareCve.id)
            .where(SoftwareCve.target_id == target_id, SoftwareCve.fingerprint == key)
            .limit(1)
        )
    else:
        stmt = (
            select(Vulnerability.id)
            .where(
                Vulnerability.target_id == target_id, Vulnerability.fingerprint == key
            )
            .limit(1)
        )
    return (await session.execute(stmt)).scalar() is not None


async def _target_value(session: AsyncSession, target_id: uuid.UUID) -> str:
    target = await session.get(Target, target_id)
    return target.target_value if target else ""


def _target(v: VulnerabilityRead) -> str:
    return v.target_value or v.host or v.ip or ""


async def _finding(
    session: AsyncSession, thread: _Key, scan_id: uuid.UUID
) -> VulnerabilityRead | None:
    stmt = (
        select(Vulnerability.id)
        .where(
            Vulnerability.scan_id == scan_id,
            Vulnerability.target_id == thread.target_id,
            Vulnerability.fingerprint == thread.asset_key,
        )
        .limit(1)
    )
    vuln_id = (await session.execute(stmt)).scalar()
    if vuln_id is None:
        return None
    return await VulnerabilityService(session).get(QueryScope.of(scan_id), vuln_id)


@dataclass
class _Turn:
    thread_id: uuid.UUID
    project_id: uuid.UUID
    target_id: uuid.UUID | None
    cfg: AIConfig
    ctx: context.Context
    facts: list[Fact]
    earlier: list[dict[str, str]]
    text: str
    mode: str | None = None
    variant: Variant | None = None
    steps: list[TraceStep] = field(default_factory=list)
    parts: list[str] = field(default_factory=list)
    usage: AgentEvent = field(default_factory=lambda: AgentEvent(DONE))


async def _asset_subject(
    session: AsyncSession, thread: _Key, ask: gather.Ask
) -> tuple[context.Context, list[Fact]] | str:
    early = await gather.asset_early(ask, thread.asset_key)
    bundle = await asset_context.load(
        session, ask.scan_id, thread.target_id, thread.asset_key
    )
    if bundle is None:
        return "Web asset not found in that scan."
    _, facts = asset_context.assess(bundle)
    sources = await gather.for_asset(ask, bundle, early)
    extend(facts, sources)
    target = await _target_value(session, thread.target_id)
    notes = await precedent.notes(
        session,
        thread.target_id,
        [(SurfaceDimension.WEB_ASSETS.value, thread.asset_key)],
    )
    ctx = asset_context.build(
        bundle, facts=facts, target=target, notes=notes, sources=sources
    )
    return ctx, facts


async def _software_subject(
    session: AsyncSession, thread: _Key, ask: gather.Ask
) -> tuple[context.Context, list[Fact]] | str:
    bundle = await software_context.load(
        session, ask.scan_id, thread.target_id, thread.asset_key
    )
    if bundle is None:
        return "Software CVE not found in that scan."
    verdict, facts = software_context.assess(bundle)
    anchors = [(SurfaceDimension.SOFTWARE.value, thread.asset_key)]
    if bundle.row.host:
        anchors.append((SurfaceDimension.WEB_ASSETS.value, bundle.row.host))
    sources = await gather.for_software(ask, bundle)
    extend(facts, sources)
    ctx = software_context.build(
        bundle,
        facts=facts,
        verdict=verdict,
        target=await _target_value(session, thread.target_id),
        notes=await precedent.notes(session, thread.target_id, anchors),
        sources=sources,
    )
    return ctx, facts


async def _subject(
    session: AsyncSession,
    thread: _Key,
    scan_id: uuid.UUID,
    variant: Variant | None = None,
    *,
    programs: bool = False,
) -> tuple[context.Context, list[Fact]] | str:
    without = variant.without if variant else frozenset()
    if thread.dimension != SurfaceDimension.VULNERABILITIES.value:
        ask = gather.Ask(
            session,
            thread.project_id,
            thread.target_id,
            scan_id,
            without,
            programs=programs,
        )
        if thread.dimension == SurfaceDimension.WEB_ASSETS.value:
            return await _asset_subject(session, thread, ask)
        return await _software_subject(session, thread, ask)
    v = await _finding(session, thread, scan_id)
    if v is None:
        return "Finding not found in that scan."
    if variant and variant.blind:
        v = v.model_copy(
            update={"state": VulnState.OPEN.value, "reason": None, "tickets": []}
        )
        variant = Variant(
            variant.without | BLIND_WITHOUT, blind=True, tools=variant.tools
        )
    held = await _reviewed(session, v, thread.project_id, variant, programs=programs)
    verdict, facts = assess(
        v, software=held.software, check=held.check, precedent=held.precedent
    )
    extend(facts, held.sources)
    ctx = context.build(
        v,
        facts=facts,
        verdict=VERDICT_LABELS[verdict],
        target=_target(v),
        check=held.check,
        precedent=held.precedent,
        notes=held.notes,
        sources=held.sources,
    )
    return ctx, facts


async def _open(  # noqa: PLR0911
    session: AsyncSession,
    user: User,
    thread_id: uuid.UUID,
    question: AskQuestion,
    variant: Variant | None = None,
) -> _Turn | str:
    service = AskService(session)
    access = await member_projects(session, user)
    thread = await service.get(user.id, thread_id, access)
    if thread is None:
        return THREAD_NOT_FOUND
    mode = await instance_mode(session)
    if refused := refusal(user, Feature.AI, mode):
        return refused
    cfg = await load_config_async(session)
    reason = availability(cfg)
    if reason or cfg is None:
        return reason or "AI is switched off."
    if await limits.exceeded(user.id, RATE_PER_MINUTE):
        return "Too many questions. Wait a minute."
    if await budget.over_daily(user.id):
        return f"{QUESTIONS_PER_DAY} questions a day reached. Ask again tomorrow."
    key = _Key(
        thread.id,
        thread.project_id,
        thread.target_id,
        thread.dimension,
        thread.asset_key,
    )
    built = await _subject(
        session,
        key,
        question.scan_id,
        variant,
        programs=holds(user, Feature.BOUNTY_HUB, mode),
    )
    if isinstance(built, str):
        return built
    ctx, facts = built
    earlier = context.history(await service.messages(key.id))
    await session.commit()
    return _Turn(
        key.id,
        key.project_id,
        key.target_id,
        cfg,
        ctx,
        facts,
        earlier,
        question.text,
        mode=mode,
        variant=variant,
    )


async def _settle(session: AsyncSession, turn: _Turn, scan_id: uuid.UUID) -> dict:
    raw, suggestion = suggest.split("".join(turn.parts)[:MAX_ANSWER_CHARS])
    clean, cites = citations.resolve(
        raw, turn.facts, turn.steps, response_lines=turn.ctx.response_lines
    )
    if not clean:
        raise AIError(NO_ANSWER)
    # Threads span rescans, but a line number belongs to one recorded response.
    for cite in cites:
        if cite.lines:
            cite.scan_id = scan_id
    usage = turn.usage
    cost = (usage.charge or turn.cfg.charge(usage.usage, usage.model or None)).usd
    # Only lock while saving. Overlapping replies must stay in pairs when
    # history is sorted by created_at, even if the second reply finishes first.
    thread = await session.get(
        AskThread, turn.thread_id, with_for_update=True, populate_existing=True
    )
    if thread is None:
        raise AIError(THREAD_NOT_FOUND)
    tick = timedelta(microseconds=1)
    asked = AskMessage(
        thread_id=turn.thread_id,
        role=MessageRole.USER.value,
        text=turn.text,
        created_at=max(utc_now(), thread.last_at + tick),
    )
    answer = AskMessage(
        thread_id=turn.thread_id,
        role=MessageRole.ASSISTANT.value,
        created_at=asked.created_at + tick,
        text=clean,
        citations=[c.model_dump(mode="json") for c in cites],
        trace=[s.model_dump() for s in turn.steps],
        flags=[f.model_dump() for f in turn.ctx.flags],
        suggestion=suggestion.model_dump() if suggestion else None,
        model=usage.model or None,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=cost,
    )
    session.add_all([asked, answer])
    if thread.title is None:
        thread.title = _title(turn.text)
    thread.input_tokens += usage.input_tokens
    thread.output_tokens += usage.output_tokens
    if cost is not None:
        thread.cost_usd = (thread.cost_usd or 0.0) + cost
    thread.last_at = answer.created_at
    await session.flush()
    thread.message_count = (
        await session.scalar(
            select(func.count())
            .select_from(AskMessage)
            .where(AskMessage.thread_id == thread.id)
        )
        or 0
    )
    await session.commit()
    await session.refresh(answer)
    await session.refresh(asked)
    return {
        "question": _message_read(asked).model_dump(mode="json"),
        "answer": _message_read(answer).model_dump(mode="json"),
        "thread": _thread_read(thread).model_dump(mode="json"),
    }


def _tooled(turn: _Turn) -> bool:
    return turn.variant is None or turn.variant.tools


async def _run(session: AsyncSession, user: User, turn: _Turn) -> AsyncIterator[str]:
    tctx = ToolContext(
        session=session,
        token=tools.identity_for(user, turn.project_id, turn.target_id, mode=turn.mode),
        ui_base_url=settings.ui_base_url,
        client=ASK_CLIENT,
    )
    steps = turn.steps
    nonce = secrets.token_hex(4)

    async def call_tool(name: str, args: dict) -> tuple[str, bool]:
        result, step = await tools.call(tctx, name, args)
        await session.commit()
        steps.append(step)
        if step.status != TraceStatus.DONE.value:
            return result, False
        n = sum(1 for s in steps if s.status == TraceStatus.DONE.value)
        fenced = f"<<untrusted {nonce}>>\n{UNTRUSTED_NOTE}\n{result}\n<<end {nonce}>>"
        return f"T{n}: {step.label}. Cite as [T{n}].\n{fenced}", True

    stream = converse(
        turn.cfg,
        system=turn.ctx.system,
        messages=[
            *turn.earlier,
            {"role": MessageRole.USER.value, "content": turn.text},
        ],
        tools=tools.agent_tools(tctx.token.features) if _tooled(turn) else [],
        call_tool=call_tool,
        task=AITask.ASK.value,
        max_rounds=MAX_TOOL_ROUNDS,
        max_calls=MAX_CALLS_PER_ROUND,
    )
    async for event in stream:
        if event.kind == TEXT:
            turn.parts.append(event.text)
            yield _frame(StreamEvent.DELTA, {"text": event.text})
        elif event.kind == CALL:
            yield _frame(
                StreamEvent.TRACE,
                {
                    "index": len(steps),
                    "tool": event.name,
                    "label": tools.label(event.name),
                    "status": TraceStatus.RUNNING.value,
                },
            )
        elif event.kind == RESULT and steps:
            yield _frame(
                StreamEvent.TRACE, {"index": len(steps) - 1, **steps[-1].model_dump()}
            )
        elif event.kind == DONE:
            turn.usage = event


async def reply(
    session: AsyncSession,
    *,
    thread_id: uuid.UUID,
    user: User,
    question: AskQuestion,
    variant: Variant | None = None,
) -> AsyncIterator[str]:
    try:
        turn = await _open(session, user, thread_id, question, variant)
        if isinstance(turn, str):
            yield _frame(StreamEvent.ERROR, {"message": turn})
            return
        with ledger.source("thread", turn.thread_id, user.id):
            async for chunk in _run(session, user, turn):
                yield chunk
        payload = await _settle(session, turn, question.scan_id)
    except AIError as exc:
        yield _frame(StreamEvent.ERROR, {"message": str(exc)})
        return
    except Exception as exc:
        logger.warning("ask reply failed", error=str(exc))
        yield _frame(StreamEvent.ERROR, {"message": ASK_FAILED})
        return
    yield _frame(StreamEvent.DONE, payload)


async def stream_reply(
    *, thread_id: uuid.UUID, user: User, question: AskQuestion
) -> AsyncIterator[str]:
    async with async_db_session() as session:
        async for chunk in reply(
            session, thread_id=thread_id, user=user, question=question
        ):
            yield chunk
