from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import datetime
from typing import Any

from sqlalchemy import cast, exists, func, literal, or_, select
from sqlalchemy.dialects.postgresql import INET

from shared.definitions.asset_query import IP_FLAGS, IP_QUERY, Op
from shared.models.port import Port
from shared.models.subdomain import Subdomain
from shared.models.vulnerability import Vulnerability

from . import predicates as preds
from .scope import QueryScope
from .terms import (
    address_match,
    cdn_match,
    date_match,
    folded_match,
    int_coerce,
    json_array_match,
    number_match,
    string_match,
    target_overlap,
)
from .values import PRIVATE_NETWORKS, asn_number
from .walk import flags, related, walker

_IPV4 = 4
_IPV6 = 6


@dataclass(frozen=True)
class IpQueryContext:
    scope: QueryScope
    now: datetime
    source: Any
    held: dict = dataclass_field(default_factory=dict, compare=False, repr=False)


def _inet(ctx: IpQueryContext):
    return preds.inet_of(ctx.source.c.ip)


def _within(ctx: IpQueryContext, cidr: str):
    return _inet(ctx).op("<<=")(cast(literal(cidr), INET))


def _port_exists(ctx: IpQueryContext, condition):
    return exists(
        select(1).where(
            ctx.scope.match(Port.scan_id), Port.ip == ctx.source.c.ip, condition
        )
    )


_FLAG_BUILDERS = {
    "new": lambda ctx: preds.address_is_new(ctx.source, ctx.scope),
    "alive": lambda ctx: ctx.source.c.is_alive.is_(True),
    "open": lambda ctx: ctx.source.c.port_count > 0,
    "sensitive": lambda ctx: ctx.source.c.sensitive.is_(True),
    "hosted": lambda ctx: ctx.source.c.host_count > 0,
    "web": lambda ctx: ctx.source.c.asset_count > 0,
    "cdn": lambda ctx: ctx.source.c.is_cdn.is_(True),
    "ptr": lambda ctx: func.jsonb_array_length(ctx.source.c.ptr_hostnames) > 0,
    "private": lambda ctx: or_(*[_within(ctx, n) for n in PRIVATE_NETWORKS]),
    "v4": lambda ctx: ctx.source.c.version == _IPV4,
    "v6": lambda ctx: ctx.source.c.version == _IPV6,
    "vulnerable": lambda ctx: preds.address_vuln(ctx.scope, ctx.source.c.ip),
    "kev": lambda ctx: preds.address_vuln(
        ctx.scope, ctx.source.c.ip, Vulnerability.is_kev.is_(True)
    ),
}

_IP_BUILDERS = {
    "target": related(lambda c, ctx: target_overlap(ctx.source.c.target_ids, c)),
    "ip": lambda c, ctx: address_match(ctx.source.c.ip, _inet(ctx), c),
    "ptr": lambda c, ctx: json_array_match(ctx.source.c.ptr_hostnames, c),
    "seen": lambda c, ctx: date_match(
        ctx.source.c.first_seen, c, ctx.now, future=False
    ),
    "asn": lambda c, ctx: number_match(
        ctx.source.c.asn, c, lambda raw: asn_number(raw, c.start, c.end)
    ),
    "org": lambda c, ctx: string_match(ctx.source.c.asn_org, c),
    "country": lambda c, ctx: string_match(ctx.source.c.country, c),
    "prefix": lambda c, ctx: string_match(ctx.source.c.prefix, c),
    "cdn": lambda c, ctx: cdn_match(ctx.source.c.cdn_name, ctx.source.c.is_cdn, c),
    "port": related(
        lambda c, ctx: _port_exists(ctx, number_match(Port.number, c, int_coerce(c)))
    ),
    "service": related(
        lambda c, ctx: _port_exists(ctx, string_match(Port.service_name, c))
    ),
    "ports": lambda c, ctx: number_match(ctx.source.c.port_count, c, int_coerce(c)),
    "host": related(
        lambda c, ctx: preds.resolved_by(
            ctx.scope,
            ctx.source.c.ip,
            folded_match(Subdomain.name, c),
            ctx.held,
            (c.op, c.values),
        )
    ),
    "hosts": lambda c, ctx: number_match(ctx.source.c.host_count, c, int_coerce(c)),
    "assets": lambda c, ctx: number_match(ctx.source.c.asset_count, c, int_coerce(c)),
    "vuln": related(
        lambda c, ctx: preds.address_vuln(
            ctx.scope, ctx.source.c.ip, string_match(Vulnerability.severity, c)
        )
    ),
    "cve": related(
        lambda c, ctx: preds.address_vuln(
            ctx.scope, ctx.source.c.ip, json_array_match(Vulnerability.cve_ids, c)
        ),
        Op.MATCH,
    ),
    "is": flags(_FLAG_BUILDERS, IP_FLAGS),
}


compile_ip_query = walker(IP_QUERY, _IP_BUILDERS)
