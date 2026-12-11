from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import (
    Text,
    and_,
    cast,
    false,
    func,
    or_,
    select,
    union_all,
)
from sqlalchemy.dialects.postgresql import JSONB

from shared.definitions.asset_query import VULN_FLAGS, VULN_QUERY, Op
from shared.definitions.evidence import Evidence
from shared.definitions.vulnerabilities import (
    EPSS_HIGH,
    SUPPRESSED_STATES,
)
from shared.models.http_asset import HttpAsset
from shared.models.ip_address import IpAddress
from shared.models.vulnerability import Vulnerability

from . import predicates as preds
from .ast import Compare, Term
from .scope import QueryScope
from .terms import (
    address_match,
    date_match,
    float_coerce,
    int_coerce,
    json_array_match,
    negate,
    number_match,
    string_match,
    target_match,
    trigram_match,
)
from .values import asn_number
from .walk import (
    as_compare,
    compare_with,
    flags,
    free_text_fields,
    related,
    walker,
)


@dataclass(frozen=True)
class VulnQueryContext:
    scope: QueryScope
    now: datetime


def _asset(condition):
    """A property of the HTTP asset the finding sits on."""
    return Vulnerability.http_asset_id.in_(select(HttpAsset.id).where(condition))


def _asset_by_host(ctx: VulnQueryContext, condition):
    reach = ctx.scope.match(HttpAsset.scan_id)
    return or_(
        _asset(and_(reach, condition)),
        Vulnerability.host.in_(select(HttpAsset.host).where(reach, condition)),
    )


def _address_meta(ctx: VulnQueryContext, condition):
    """A property of the address the finding sits on."""
    return Vulnerability.ip.in_(
        select(IpAddress.ip).where(ctx.scope.match(IpAddress.scan_id), condition)
    )


_FLAG_BUILDERS = {
    "new": lambda ctx: preds.vuln_is_new(ctx.scope),
    "kev": lambda _ctx: Vulnerability.is_kev.is_(True),
    "ransomware": lambda _ctx: Vulnerability.kev_ransomware.is_(True),
    "overdue": lambda _ctx: and_(
        Vulnerability.kev_due_date.isnot(None),
        Vulnerability.kev_due_date < func.current_date(),
    ),
    "weaponised": lambda _ctx: Vulnerability.poc_count > 0,
    "untestable": lambda _ctx: Vulnerability.template_available.is_(False),
    "cve": lambda _ctx: func.jsonb_array_length(cast(Vulnerability.cve_ids, JSONB)) > 0,
    "exploitable": lambda _ctx: or_(
        Vulnerability.is_kev.is_(True), Vulnerability.epss_score >= EPSS_HIGH
    ),
    "cross-checked": lambda ctx: preds.vuln_corroborated(ctx.scope),
    "proven": lambda _ctx: Vulnerability.evidence == Evidence.PROVEN.value,
    "recorded": lambda _ctx: and_(
        Vulnerability.request.isnot(None), Vulnerability.response.isnot(None)
    ),
    "extracted": lambda _ctx: (
        func.jsonb_array_length(cast(Vulnerability.extracted_results, JSONB)) > 0
    ),
    "web": lambda _ctx: Vulnerability.http_asset_id.isnot(None),
    "cdn": lambda ctx: _asset(
        and_(ctx.scope.match(HttpAsset.scan_id), HttpAsset.is_cdn.is_(True))
    ),
    "triaged": lambda ctx: preds.vuln_triaged(ctx.scope),
    "open": lambda ctx: negate(preds.vuln_triaged(ctx.scope)),
    "suppressed": lambda ctx: preds.vuln_state_in(ctx.scope, SUPPRESSED_STATES),
    "ticketed": lambda ctx: preds.vuln_ticketed(ctx.scope),
    "verified": lambda ctx: preds.vuln_verified(ctx.scope),
}


def _state_match(cmp: Compare, ctx: VulnQueryContext):
    values = [v.lower().replace("-", "_").replace(" ", "_") for v in cmp.values]
    matched = preds.vuln_state_in(ctx.scope, values)
    return negate(matched) if cmp.op is Op.NE else matched


def _ticket_match(cmp: Compare, ctx: VulnQueryContext):
    values = [v.lower().replace("-", "_").replace(" ", "_") for v in cmp.values]
    matched = preds.vuln_ticketed(ctx.scope, values)
    return negate(matched) if cmp.op is Op.NE else matched


def _verification_match(cmp: Compare, ctx: VulnQueryContext):
    values = [v.lower().replace("-", "_").replace(" ", "_") for v in cmp.values]
    matched = preds.vuln_verdict(ctx.scope, values)
    return negate(matched) if cmp.op is Op.NE else matched


def _evidence_match(cmp: Compare, ctx: VulnQueryContext):
    branches = [preds.vuln_evidence(ctx.scope, raw.lower()) for raw in cmp.values]
    matched = or_(*branches)
    return negate(matched) if cmp.op is Op.NE else matched


_VULN_BUILDERS = {
    "target": lambda c, _ctx: target_match(Vulnerability.target_id, c),
    "name": lambda c, _ctx: trigram_match(Vulnerability.template_name, c),
    "template": lambda c, _ctx: trigram_match(Vulnerability.template_id, c),
    "severity": lambda c, _ctx: string_match(Vulnerability.severity, c),
    "type": lambda c, _ctx: string_match(Vulnerability.protocol, c),
    "scanner": lambda c, _ctx: string_match(Vulnerability.scanner, c),
    "tag": lambda c, _ctx: json_array_match(Vulnerability.tags, c),
    "matcher": lambda c, _ctx: string_match(Vulnerability.matcher_name, c),
    "extracted": lambda c, _ctx: string_match(
        cast(Vulnerability.extracted_results, Text), c
    ),
    "author": lambda c, _ctx: json_array_match(Vulnerability.authors, c),
    "cve": lambda c, _ctx: json_array_match(Vulnerability.cve_ids, c),
    "cwe": lambda c, _ctx: json_array_match(Vulnerability.cwe_ids, c),
    "cvss": lambda c, _ctx: number_match(Vulnerability.cvss_score, c, float_coerce(c)),
    "epss": lambda c, _ctx: number_match(Vulnerability.epss_score, c, float_coerce(c)),
    "exploit": lambda c, _ctx: number_match(
        Vulnerability.exploit_score, c, int_coerce(c)
    ),
    "poc": lambda c, _ctx: number_match(Vulnerability.poc_count, c, int_coerce(c)),
    "signal": lambda c, _ctx: json_array_match(Vulnerability.intel_kinds, c),
    "host": lambda c, _ctx: trigram_match(Vulnerability.host, c),
    "location": lambda c, _ctx: trigram_match(Vulnerability.matched_at, c),
    "ip": lambda c, _ctx: address_match(
        Vulnerability.ip, preds.inet_of(Vulnerability.ip), c
    ),
    "port": lambda c, _ctx: number_match(Vulnerability.port, c, int_coerce(c)),
    "status": related(
        lambda c, ctx: _asset(
            and_(
                ctx.scope.match(HttpAsset.scan_id),
                number_match(HttpAsset.status_code, c, int_coerce(c)),
            )
        )
    ),
    "tech": related(
        lambda c, ctx: _asset_by_host(ctx, json_array_match(HttpAsset.tech, c)),
        Op.MATCH,
    ),
    "asn": related(
        lambda c, ctx: _address_meta(
            ctx,
            number_match(IpAddress.asn, c, lambda raw: asn_number(raw, c.start, c.end)),
        )
    ),
    "country": related(
        lambda c, ctx: _address_meta(ctx, string_match(IpAddress.country, c))
    ),
    "state": _state_match,
    "ticket": _ticket_match,
    "verification": _verification_match,
    "evidence": _evidence_match,
    "seen": lambda c, ctx: date_match(
        Vulnerability.discovered_at, c, ctx.now, future=False
    ),
    "is": flags(_FLAG_BUILDERS, VULN_FLAGS),
}


def _free_text(term: Term, ctx: VulnQueryContext):
    """One id lookup per free-text field."""
    branches = [
        compare_with(_VULN_BUILDERS, as_compare(term, field), ctx)
        for field in free_text_fields(VULN_QUERY)
    ]
    if not branches:
        return false()
    reach = ctx.scope.match(Vulnerability.scan_id)
    reachable = union_all(
        *[
            select(Vulnerability.id).where(reach, branch).correlate(None)
            for branch in branches
        ]
    ).subquery()
    return Vulnerability.id.in_(select(reachable.c.id))


compile_vuln_query = walker(VULN_QUERY, _VULN_BUILDERS, term=_free_text)
