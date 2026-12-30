from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import bindparam, delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.target_names import target_names
from shared.definitions.ai import TASK_FEATURE, AITask
from shared.definitions.interest import (
    BAND_FLOOR,
    BAND_LABELS,
    BAND_ORDER,
    BAND_TONES,
    JUDGEMENT_SOURCES,
    KEYWORD_FIELD_LABELS,
    KINDS,
    MATCHER_FIELDS,
    MAX_RULES,
    MAX_SCORE,
    RULE_MODE_LABELS,
    SOURCE_HELP,
    SOURCE_LABELS,
    InterestKind,
    InterestSource,
    RuleMode,
    coerce_kind,
    kind_label,
    kind_weight,
)
from shared.enums.scan import SCAN_TERMINAL_STATUSES, ScanStatus
from shared.logging import get_logger
from shared.models.interest import (
    BandEntry,
    InterestCatalog,
    InterestDismissal,
    InterestFilter,
    InterestPage,
    InterestRow,
    InterestRule,
    InterestRuleCreate,
    InterestRuleRead,
    InterestRuleUpdate,
    InterestSignal,
    InterestSummary,
    KindEntry,
    RulePreview,
    RuleSuggestion,
    SignalRead,
    SourceEntry,
)
from shared.models.scan import Scan
from shared.models.subdomain import Subdomain
from shared.services.ai import ledger
from shared.services.asset_query import compile_query, lead_cache, parse_query
from shared.services.asset_query.ast import QuerySyntaxError
from shared.services.asset_query.compiler import QueryContext
from shared.services.asset_query.scope import QueryScope
from shared.services.celery_dispatch import dispatch_interest_evaluation
from shared.services.interest import HOST_ROLLUP_SQL, signature
from shared.services.scan_scope import census_only
from shared.utils.datetime import utc_now

logger = get_logger(__name__)

PREVIEW_CAP = 2000
SAMPLE = 5


class InterestError(ValueError):
    """The rule cannot be stored as written."""


def catalog() -> InterestCatalog:
    return InterestCatalog(
        kinds=[
            KindEntry(
                key=k.key, label=k.label, help=k.help, weight=k.weight, tone=k.tone
            )
            for k in KINDS
        ],
        sources=[
            SourceEntry(
                key=key,
                label=label,
                help=SOURCE_HELP.get(key, ""),
                judgement=key in JUDGEMENT_SOURCES,
            )
            for key, label in SOURCE_LABELS.items()
        ],
        bands=[
            BandEntry(
                key=band,
                label=BAND_LABELS[band],
                tone=BAND_TONES[band],
                floor=BAND_FLOOR[band],
            )
            for band in BAND_ORDER
        ],
        modes=dict(RULE_MODE_LABELS),
        keyword_fields=dict(KEYWORD_FIELD_LABELS),
        max_score=MAX_SCORE,
    )


def _editable(rule: InterestRule, project_id: uuid.UUID, superuser: bool) -> bool:
    if rule.project_id is None:
        return superuser
    return rule.project_id == project_id


def _to_read(rule: InterestRule, matches: int | None = None) -> InterestRuleRead:
    return InterestRuleRead(
        id=rule.id,
        project_id=rule.project_id,
        name=rule.name,
        description=rule.description,
        mode=rule.mode,
        query=rule.query,
        keywords=list(rule.keywords or []),
        keyword_fields=list(rule.keyword_fields or []),
        live_only=rule.live_only,
        kind=rule.kind,
        kind_label=kind_label(rule.kind),
        weight=rule.weight if rule.weight is not None else kind_weight(rule.kind),
        enabled=rule.enabled,
        builtin=rule.builtin,
        notify=rule.notify,
        updated_at=rule.updated_at,
        matches=matches,
    )


def _clearable(field: str) -> bool:
    """An explicit null may only be stored where the column accepts one."""
    column = InterestRule.__table__.columns.get(field)
    return column is not None and column.nullable


class InterestReadService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ensure_builtin(self) -> None:
        from interest.presets import PRESETS, drift, row_values  # noqa: PLC0415

        rows = {
            row.name: row
            for row in (
                await self.session.execute(
                    select(InterestRule).where(InterestRule.builtin.is_(True))
                )
            )
            .scalars()
            .all()
        }
        changed = False
        for preset in PRESETS:
            current = rows.get(preset.name)
            if current is not None:
                for key, value in drift(current, preset).items():
                    setattr(current, key, value)
                    current.updated_at = utc_now()
                    changed = True
                continue
            self.session.add(InterestRule(**row_values(preset)))
            changed = True
        if changed:
            await self.session.commit()

    async def rules(self, project_id: uuid.UUID) -> list[InterestRuleRead]:
        await self.ensure_builtin()
        rows = (
            (
                await self.session.execute(
                    select(InterestRule)
                    .where(
                        or_(
                            InterestRule.project_id.is_(None),
                            InterestRule.project_id == project_id,
                        )
                    )
                    .order_by(InterestRule.builtin.desc(), InterestRule.name)
                )
            )
            .scalars()
            .all()
        )
        counts = await self._match_counts(project_id)
        return [_to_read(row, counts.get(row.id, 0)) for row in rows]

    async def _match_counts(self, project_id: uuid.UUID) -> dict[uuid.UUID, int]:
        rows = await self.session.execute(
            select(
                InterestSignal.rule_id,
                func.count(func.distinct(InterestSignal.host)),
            )
            .where(
                InterestSignal.project_id == project_id,
                InterestSignal.rule_id.isnot(None),
            )
            .group_by(InterestSignal.rule_id)
        )
        return {row[0]: int(row[1]) for row in rows}

    def _validate(self, query: str) -> None:
        if not query.strip():
            return
        try:
            compile_query(
                parse_query(query),
                QueryContext(scope=QueryScope((uuid.uuid4(),)), now=utc_now()),
            )
        except QuerySyntaxError as exc:
            raise InterestError(exc.message) from exc

    async def create(
        self, payload: InterestRuleCreate, project_id: uuid.UUID, user_id: uuid.UUID
    ) -> InterestRuleRead:
        total = await self.session.scalar(
            select(func.count(InterestRule.id)).where(
                InterestRule.project_id == project_id
            )
        )
        if int(total or 0) >= MAX_RULES:
            msg = f"A project may hold {MAX_RULES} rules."
            raise InterestError(msg)

        mode = (
            payload.mode if payload.mode in RULE_MODE_LABELS else RuleMode.QUERY.value
        )
        keywords = [w.strip() for w in payload.keywords if w.strip()]
        if mode == RuleMode.KEYWORD.value and not keywords:
            msg = "Add at least one keyword."
            raise InterestError(msg)
        if mode == RuleMode.QUERY.value:
            if not payload.query.strip():
                msg = "Add a query."
                raise InterestError(msg)
            self._validate(payload.query)

        rule = InterestRule(
            project_id=project_id,
            name=payload.name.strip(),
            description=payload.description,
            mode=mode,
            query=payload.query.strip(),
            keywords=keywords,
            keyword_fields=[
                f for f in payload.keyword_fields if f in KEYWORD_FIELD_LABELS
            ]
            or ["host"],
            live_only=payload.live_only,
            kind=coerce_kind(payload.kind),
            weight=payload.weight,
            enabled=payload.enabled,
            builtin=False,
            notify=payload.notify,
            created_by=user_id,
            edited_by=user_id,
        )
        self.session.add(rule)
        await self.session.commit()
        await self.session.refresh(rule)
        return _to_read(rule, 0)

    async def update(
        self,
        rule_id: uuid.UUID,
        payload: InterestRuleUpdate,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        superuser: bool = False,
    ) -> InterestRuleRead | None:
        rule = await self.session.get(InterestRule, rule_id)
        if rule is None or not _editable(rule, project_id, superuser):
            return None
        data = payload.model_dump(exclude_unset=True)

        if rule.builtin:
            from interest.presets import USER_FIELDS  # noqa: PLC0415

            data = {k: v for k, v in data.items() if k in USER_FIELDS}

        if "query" in data and data["query"] is not None:
            self._validate(data["query"])
        if "keywords" in data and data["keywords"] is not None:
            data["keywords"] = [w.strip() for w in data["keywords"] if w.strip()]
        if "keyword_fields" in data and data["keyword_fields"] is not None:
            data["keyword_fields"] = [
                f for f in data["keyword_fields"] if f in KEYWORD_FIELD_LABELS
            ] or ["host"]
        if "kind" in data and data["kind"] is not None:
            data["kind"] = coerce_kind(data["kind"])

        for key, value in data.items():
            if value is None and not _clearable(key):
                continue
            setattr(rule, key, value)
        if any(key in MATCHER_FIELDS for key in data):
            rule.edited_by = user_id
        rule.updated_at = utc_now()
        self.session.add(rule)
        await self.session.commit()
        await self.session.refresh(rule)
        return _to_read(rule)

    async def delete(self, rule_id: uuid.UUID, project_id: uuid.UUID) -> bool:
        rule = await self.session.get(InterestRule, rule_id)
        if rule is None or rule.builtin or rule.project_id != project_id:
            return False
        await self.session.delete(rule)
        await self.session.commit()
        return True

    async def preview(
        self,
        query: str,
        scan_id: uuid.UUID | None,
        project_id: uuid.UUID | None = None,
    ) -> RulePreview:
        if not query.strip():
            return RulePreview()
        try:
            node = parse_query(query)
        except QuerySyntaxError as exc:
            return RulePreview(error=exc.message)
        if scan_id is None:
            return RulePreview()
        try:
            predicate = compile_query(
                node, QueryContext(scope=QueryScope((scan_id,)), now=utc_now())
            )
        except QuerySyntaxError as exc:
            return RulePreview(error=exc.message)

        stmt = select(Subdomain.name).where(
            Subdomain.scan_id == scan_id, Subdomain.is_excluded.is_(False)
        )
        if project_id is not None:
            stmt = stmt.where(Subdomain.project_id == project_id)
        if predicate is not None:
            stmt = stmt.where(predicate)
        rows = (await self.session.execute(stmt.limit(PREVIEW_CAP))).scalars().all()
        return RulePreview(
            matches=len(rows),
            capped=len(rows) >= PREVIEW_CAP,
            sample=list(rows[:SAMPLE]),
        )

    async def _applicable(self, project_id: uuid.UUID) -> list[InterestRule]:
        return list(
            (
                await self.session.execute(
                    select(InterestRule).where(
                        InterestRule.enabled.is_(True),
                        or_(
                            InterestRule.project_id.is_(None),
                            InterestRule.project_id == project_id,
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )

    def _filtered(self, scope: QueryScope, f: InterestFilter):
        stmt = select(Subdomain).where(
            scope.match(Subdomain.scan_id),
            Subdomain.interest_band.isnot(None),
        )
        if f.q:
            stmt = stmt.where(Subdomain.name.ilike(f"%{f.q.strip()}%"))
        if f.bands:
            stmt = stmt.where(Subdomain.interest_band.in_(f.bands))
        if f.kinds:
            stmt = stmt.where(
                select(1)
                .where(
                    InterestSignal.subdomain_id == Subdomain.id,
                    scope.match(InterestSignal.scan_id),
                    InterestSignal.kind.in_(f.kinds),
                )
                .exists()
            )
        if f.sources:
            stmt = stmt.where(
                select(1)
                .where(
                    InterestSignal.subdomain_id == Subdomain.id,
                    scope.match(InterestSignal.scan_id),
                    InterestSignal.source.in_(f.sources),
                )
                .exists()
            )
        return stmt

    async def page(
        self, scope: QueryScope, f: InterestFilter, scan: Scan | None = None
    ) -> InterestPage:
        stmt = self._filtered(scope, f)
        total = int(
            await self.session.scalar(select(func.count()).select_from(stmt.subquery()))
            or 0
        )
        descending = f.order != "asc"
        column = Subdomain.name if f.sort == "host" else Subdomain.interest_score
        ordering = column.desc() if descending else column.asc()
        rows = (
            (
                await self.session.execute(
                    stmt.order_by(ordering, Subdomain.name)
                    .offset(f.offset)
                    .limit(f.limit)
                )
            )
            .scalars()
            .all()
        )
        signals = await self._signals(scope, [r.id for r in rows])
        names = await target_names(self.session, (r.target_id for r in rows))
        return InterestPage(
            rows=[
                self._row(r, signals.get(r.id, []), names.get(r.target_id))
                for r in rows
            ],
            total=total,
            summary=await self.summary(scope, scan),
        )

    async def _signals(
        self, scope: QueryScope, ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[InterestSignal]]:
        if not ids:
            return {}
        rows = (
            (
                await self.session.execute(
                    select(InterestSignal)
                    .where(
                        scope.match(InterestSignal.scan_id),
                        InterestSignal.subdomain_id.in_(ids),
                    )
                    .order_by(InterestSignal.weight.desc())
                )
            )
            .scalars()
            .all()
        )
        grouped: dict[uuid.UUID, list[InterestSignal]] = defaultdict(list)
        for row in rows:
            grouped[row.subdomain_id].append(row)
        return grouped

    def _row(
        self,
        host: Subdomain,
        signals: list[InterestSignal],
        target_value: str | None = None,
    ) -> InterestRow:
        kinds = list(host.interest_kinds or [])
        return InterestRow(
            subdomain_id=host.id,
            target_id=host.target_id,
            target_value=target_value,
            host=host.name,
            score=host.interest_score,
            band=host.interest_band or "",
            kinds=kinds,
            sources=sorted({s.source for s in signals}),
            signals=[
                SignalRead(
                    source=s.source,
                    kind=s.kind,
                    kind_label=kind_label(s.kind),
                    label=s.label,
                    reason=s.reason,
                    evidence=s.evidence,
                    weight=s.weight,
                    rule_id=s.rule_id,
                    model=s.model,
                    judgement=s.source in JUDGEMENT_SOURCES,
                )
                for s in signals
            ],
            http_status=host.http_status,
            page_title=host.page_title,
            tech=list(host.tech or []),
            webserver=host.webserver,
            resolved_ips=list(host.resolved_ips or []),
            asn=host.asn,
            asn_org=host.asn_org,
            is_cdn=host.is_cdn,
            screenshot_path=host.screenshot_path,
            is_new=InterestKind.NEWLY_APPEARED.value in kinds,
        )

    async def summary(
        self, scope: QueryScope, scan: Scan | None = None
    ) -> InterestSummary:
        from shared.services.ai.config import load_config_async  # noqa: PLC0415

        bands = {
            row[0]: int(row[1])
            for row in await self.session.execute(
                select(Subdomain.interest_band, func.count(Subdomain.id))
                .where(
                    scope.match(Subdomain.scan_id),
                    Subdomain.interest_band.isnot(None),
                )
                .group_by(Subdomain.interest_band)
            )
        }
        sources = {
            row[0]: int(row[1])
            for row in await self.session.execute(
                select(
                    InterestSignal.source,
                    func.count(func.distinct(InterestSignal.subdomain_id)),
                )
                .where(scope.match(InterestSignal.scan_id))
                .group_by(InterestSignal.source)
            )
        }
        kinds = {
            row[0]: int(row[1])
            for row in await self.session.execute(
                select(
                    InterestSignal.kind,
                    func.count(func.distinct(InterestSignal.subdomain_id)),
                )
                .where(scope.match(InterestSignal.scan_id))
                .group_by(InterestSignal.kind)
            )
        }
        targets = select(Scan.target_id).where(Scan.id.in_(scope.ids))
        dismissed = int(
            await self.session.scalar(
                select(func.count(InterestDismissal.id)).where(
                    InterestDismissal.target_id.in_(targets)
                )
            )
            or 0
        )
        cfg = await load_config_async(self.session)
        project_id = scan.project_id if scan else scope.project_id
        rules = await self._applicable(project_id) if project_id else []
        return InterestSummary(
            total=sum(bands.values()),
            bands=bands,
            sources=sources,
            kinds=kinds,
            dismissed=dismissed,
            judged_hosts=sources.get(InterestSource.AI.value, 0),
            judged_at=scan.interest_judged_at if scan else None,
            model=scan.interest_model if scan else None,
            ai_available=bool(cfg and cfg.available),
            ai_enabled=bool(
                cfg and cfg.allows(TASK_FEATURE[AITask.ASSET_JUDGEMENT.value])
            ),
            stale=bool(scan)
            and scan.status in SCAN_TERMINAL_STATUSES
            and scan.interest_signature != signature(rules),
        )

    async def dismiss(
        self,
        *,
        target_id: uuid.UUID,
        project_id: uuid.UUID,
        host: str,
        kind: str,
        note: str | None,
        user_id: uuid.UUID,
    ) -> None:
        await self._dismiss(
            target_id=target_id,
            project_id=project_id,
            host=host,
            kind=kind,
            note=note,
            user_id=user_id,
        )
        await self.session.commit()
        await lead_cache.bump((target_id,))

    async def _dismiss(
        self,
        *,
        target_id: uuid.UUID,
        project_id: uuid.UUID,
        host: str,
        kind: str,
        note: str | None,
        user_id: uuid.UUID,
    ) -> None:
        existing = await self.session.scalar(
            select(InterestDismissal).where(
                InterestDismissal.target_id == target_id,
                InterestDismissal.host == host,
                InterestDismissal.kind == kind,
            )
        )
        if existing is None:
            self.session.add(
                InterestDismissal(
                    target_id=target_id,
                    project_id=project_id,
                    host=host,
                    kind=kind,
                    note=note,
                    created_by=user_id,
                )
            )
        await self.session.execute(
            delete(InterestSignal).where(
                InterestSignal.target_id == target_id,
                InterestSignal.host == host,
                *([InterestSignal.kind == kind] if kind else []),
            )
        )
        await self.session.execute(
            text(HOST_ROLLUP_SQL).bindparams(
                bindparam("tid", target_id),
                bindparam("host", host),
                bindparam("cap", MAX_SCORE),
            )
        )

    async def dismiss_many(
        self,
        rows: list[tuple[uuid.UUID, uuid.UUID, str, str]],
        user_id: uuid.UUID,
    ) -> int:
        for target_id, project_id, host, kind in dict.fromkeys(rows):
            await self._dismiss(
                target_id=target_id,
                project_id=project_id,
                host=host,
                kind=kind,
                note=None,
                user_id=user_id,
            )
        await self.session.commit()
        if rows:
            await lead_cache.bump({target_id for target_id, *_ in rows})
        return len(rows)

    async def restore(
        self, dismissal_id: uuid.UUID, project_id: uuid.UUID | None = None
    ) -> bool:
        row = await self.session.get(InterestDismissal, dismissal_id)
        if row is None or (project_id is not None and row.project_id != project_id):
            return False
        target_id = row.target_id
        await self.session.delete(row)
        await self.session.commit()
        await lead_cache.bump((target_id,))
        latest = await self.session.scalar(
            select(Scan.id)
            .where(
                Scan.target_id == target_id,
                Scan.status == ScanStatus.COMPLETED.value,
                census_only(),
            )
            .order_by(func.coalesce(Scan.started_at, Scan.created_at).desc())
            .limit(1)
        )
        if latest is not None:
            try:
                dispatch_interest_evaluation(str(latest), include_ai=False)
            except Exception:
                logger.warning("interest evaluation dispatch failed", exc_info=True)
        return True

    async def dismissals(self, *, project_id: uuid.UUID) -> list[InterestDismissal]:
        stmt = select(InterestDismissal).where(
            InterestDismissal.project_id == project_id
        )
        return list(
            (
                await self.session.execute(
                    stmt.order_by(InterestDismissal.created_at.desc()).limit(500)
                )
            )
            .scalars()
            .all()
        )

    async def suggestions(self, scan: Scan) -> list[RuleSuggestion]:
        """Rule proposals, each counted against this scan."""
        from interest.providers.ai.suggest import (  # noqa: PLC0415
            MAX_EXAMPLES,
            propose_async,
        )
        from shared.services.ai.config import load_config_async  # noqa: PLC0415

        cfg = await load_config_async(self.session)
        if cfg is None:
            return []

        rows = (
            await self.session.execute(
                select(InterestSignal.host, InterestSignal.kind, InterestSignal.reason)
                .where(
                    InterestSignal.scan_id == scan.id,
                    InterestSignal.source == InterestSource.AI.value,
                    InterestSignal.reason != "",
                )
                .order_by(InterestSignal.weight.desc())
                .limit(MAX_EXAMPLES)
            )
        ).all()
        if not rows:
            return []

        examples = [
            {"host": r.host, "reason_kind": r.kind, "reason": r.reason} for r in rows
        ]
        existing = {
            (row or "").strip()
            for row in (
                await self.session.execute(
                    select(InterestRule.query).where(
                        or_(
                            InterestRule.project_id.is_(None),
                            InterestRule.project_id == scan.project_id,
                        )
                    )
                )
            ).scalars()
        }

        await self.session.commit()
        with ledger.source("scan", scan.id):
            proposed = await propose_async(self.session, cfg, examples)
        out: list[RuleSuggestion] = []
        for item in proposed:
            query = item["query"]
            if query in existing:
                continue
            preview = await self.preview(query, scan.id, scan.project_id)
            if preview.error or preview.matches == 0:
                continue
            out.append(
                RuleSuggestion(
                    name=item["name"],
                    kind=item["kind"],
                    kind_label=item["kind_label"],
                    query=query,
                    reason=item["reason"],
                    matches=preview.matches,
                )
            )
        await self.session.commit()
        return out
