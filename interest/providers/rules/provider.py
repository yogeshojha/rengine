"""Saved queries and keyword lists."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.exc import DataError

from interest.base import InterestProvider, RawSignal
from interest.context import InterestContext
from shared.definitions.features import Feature
from shared.definitions.interest import (
    KEYWORD_FIELD_LABELS,
    MAX_EVIDENCE,
    MAX_REASON,
    InterestSource,
    RuleMode,
    kind_label,
    kind_weight,
)
from shared.logging import get_logger
from shared.models.interest import InterestRule
from shared.models.subdomain import Subdomain
from shared.services.asset_query import (
    QueryContext,
    QueryScope,
    compile_query,
    parse_query,
)
from shared.services.asset_query.ast import QuerySyntaxError
from shared.services.asset_query.withheld import withholding
from shared.services.features import refusal_sync
from shared.utils.text import counted

logger = get_logger(__name__)

MAX_HOSTS_PER_RULE = 500


def rule_query(rule: InterestRule) -> str:
    """A keyword list compiles to a query."""
    if rule.mode != RuleMode.KEYWORD.value:
        return rule.query.strip()
    words = [w.strip() for w in (rule.keywords or []) if str(w).strip()]
    if not words:
        return ""
    fields = [f for f in (rule.keyword_fields or []) if f in KEYWORD_FIELD_LABELS] or [
        "host"
    ]
    listed = ",".join(_escape(w) for w in words)
    parts = [f"{field}:[{listed}]" for field in fields]
    query = parts[0] if len(parts) == 1 else "(" + " or ".join(parts) + ")"
    return f"{query} and is:live" if rule.live_only else query


def _escape(word: str) -> str:
    cleaned = (
        word.replace('"', "")
        .replace(",", "")
        .replace("]", "")
        .replace("\\", "")
        .strip()
    )
    return f'"{cleaned}"' if " " in cleaned else cleaned


class RulesProvider(InterestProvider):
    name = "rules"
    source = InterestSource.RULE.value
    emits = (InterestSource.KEYWORD.value, InterestSource.RULE.value)
    title = "Rules"
    order = 10

    def __init__(self) -> None:
        self.warnings: list[str] = []
        self._masked: dict = {}

    def _withheld(self, ctx: InterestContext, rule: InterestRule) -> bool:
        """Whether the account that last wrote the rule reads secret values."""
        if rule.builtin:
            return False
        if rule.edited_by not in self._masked:
            self._masked[rule.edited_by] = (
                refusal_sync(ctx.session, rule.edited_by, Feature.SECRETS) is not None
            )
        return self._masked[rule.edited_by]

    def evaluate(self, ctx: InterestContext) -> Iterable[RawSignal]:
        self.warnings = []
        self._masked = {}
        query_ctx = QueryContext(scope=QueryScope((ctx.scan.id,)), now=ctx.now)
        for rule in ctx.rules:
            if not rule.enabled:
                continue
            yield from self._one(ctx, rule, query_ctx)

    def _one(
        self, ctx: InterestContext, rule: InterestRule, query_ctx: QueryContext
    ) -> Iterable[RawSignal]:
        text_query = rule_query(rule)
        if not text_query:
            return
        try:
            with withholding(self._withheld(ctx, rule)):
                predicate = compile_query(parse_query(text_query), query_ctx)
        except QuerySyntaxError as exc:
            logger.warning(
                "interest rule did not compile", rule=rule.name, error=exc.message
            )
            return
        if predicate is None:
            return

        where = (
            Subdomain.scan_id == ctx.scan.id,
            Subdomain.is_excluded.is_(False),
            predicate,
        )
        stmt = (
            select(Subdomain.id, Subdomain.name)
            .where(*where)
            .limit(MAX_HOSTS_PER_RULE + 1)
        )
        source = (
            InterestSource.KEYWORD.value
            if rule.mode == RuleMode.KEYWORD.value
            else InterestSource.RULE.value
        )
        weight = rule.weight if rule.weight is not None else kind_weight(rule.kind)
        reason = (rule.description or kind_label(rule.kind))[:MAX_REASON]
        try:
            with ctx.session.begin_nested():
                rows = ctx.session.execute(stmt).all()
                if len(rows) > MAX_HOSTS_PER_RULE:
                    total = ctx.session.execute(
                        select(func.count()).select_from(Subdomain).where(*where)
                    ).scalar_one()
                    self.warnings.append(
                        f"{counted(total - MAX_HOSTS_PER_RULE, 'web asset')} over the "
                        f"{MAX_HOSTS_PER_RULE} cap not flagged by rule {rule.name}."
                    )
                    rows = rows[:MAX_HOSTS_PER_RULE]
        except DataError as exc:
            logger.warning(
                "interest rule did not run", rule=rule.name, error=str(exc.orig)[:200]
            )
            return
        for row in rows:
            yield RawSignal(
                subdomain_id=row.id,
                host=row.name,
                source=source,
                key=str(rule.id),
                kind=rule.kind,
                weight=weight,
                label=rule.name,
                reason=reason,
                evidence=text_query[:MAX_EVIDENCE],
                rule_id=rule.id,
            )
