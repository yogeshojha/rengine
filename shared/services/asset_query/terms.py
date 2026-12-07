from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from sqlalchemy import (
    BigInteger,
    Text,
    and_,
    cast,
    exists,
    false,
    func,
    literal,
    not_,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.dialects.postgresql import array as pg_array

from shared.definitions.asset_query import FieldType, Op
from shared.models.target import Target

from .ast import Compare, QuerySyntaxError
from .values import (
    IPV4_RE,
    exact,
    is_relative,
    like,
    moment,
    network,
    scaled_number,
    split_range,
)

_ONE_DAY = timedelta(days=1)
_FLIPPED = {Op.GT: Op.LT, Op.GTE: Op.LTE, Op.LT: Op.GT, Op.LTE: Op.GTE}
_TRUTHY = {"yes", "true", "1", "any", "present"}
_FALSY = {"no", "false", "0", "none", "absent"}
_EMPTY_ARRAY = "[]"
TRIGRAM_MIN = 3
NEGATIVE = (Op.NE, Op.NRE)


def negate(expr):
    return not_(func.coalesce(expr, false()))


def affirmed(cmp: Compare, equal: Op = Op.EQ) -> Compare:
    """The positive form of a comparison, `!=` read as `equal` and `!~` as `~`."""
    if cmp.op is Op.NE:
        return replace(cmp, op=equal)
    return replace(cmp, op=Op.RE) if cmp.op is Op.NRE else cmp


def threshold(col, op: Op, value):
    if op is Op.GT:
        return col > value
    if op is Op.GTE:
        return col >= value
    if op is Op.LT:
        return col < value
    if op is Op.LTE:
        return col <= value
    if op is Op.NE:
        return or_(col.is_(None), col != value)
    return col == value


def string_match(col, cmp: Compare):
    if cmp.op is Op.MATCH:
        return or_(*[col.ilike(like(v), escape="\\") for v in cmp.values])
    lowered = [v.lower() for v in cmp.values]
    if cmp.op is Op.EQ:
        return func.lower(col).in_(lowered)
    if cmp.op is Op.NE:
        return or_(col.is_(None), negate(func.lower(col).in_(lowered)))
    matched = or_(*[col.op("~*")(v) for v in cmp.values])
    if cmp.op is Op.RE:
        return matched
    return or_(col.is_(None), negate(matched))


def trigram_match(col, cmp: Compare):
    """`string_match` for a column with a trigram index, equality as an anchored ILIKE."""
    if cmp.op not in (Op.EQ, Op.NE):
        return string_match(col, cmp)
    lowered = [v.lower() for v in cmp.values]
    parts = [col.ilike(exact(v), escape="\\") for v in lowered if len(v) >= TRIGRAM_MIN]
    short = [v for v in lowered if len(v) < TRIGRAM_MIN]
    if short:
        parts.append(func.lower(col).in_(short))
    matched = or_(*parts)
    if cmp.op is Op.EQ:
        return matched
    return or_(col.is_(None), negate(matched))


def folded_match(col, cmp: Compare):
    """`string_match` for a column stored lowercase."""
    lowered = [v.lower() for v in cmp.values]
    if cmp.op is Op.MATCH:
        return or_(*[col.like(like(v), escape="\\") for v in lowered])
    if cmp.op is Op.EQ:
        return col.in_(lowered)
    if cmp.op is Op.NE:
        return or_(col.is_(None), negate(col.in_(lowered)))
    return string_match(col, cmp)


def target_match(column, cmp: Compare):
    """Rows whose target id belongs to a target whose value matches."""
    return column.in_(select(Target.id).where(string_match(Target.target_value, cmp)))


def target_overlap(column, cmp: Compare):
    """The same test where a row carries several targets, as a shared address does."""
    wanted = (
        select(func.array_agg(Target.id))
        .where(string_match(Target.target_value, cmp))
        .scalar_subquery()
    )
    return func.coalesce(column, pg_array([], type_=column.type)).op("&&")(
        func.coalesce(wanted, pg_array([], type_=column.type))
    )


def number_match(col, cmp: Compare, coerce):
    if cmp.op in (Op.MATCH, Op.EQ, Op.NE):
        branches = []
        for raw in cmp.values:
            bounds = split_range(raw)
            if bounds is None:
                branches.append(col == coerce(raw))
            else:
                branches.append(
                    and_(col >= coerce(bounds[0]), col <= coerce(bounds[1]))
                )
        matched = or_(*branches)
        return or_(col.is_(None), negate(matched)) if cmp.op is Op.NE else matched
    return threshold(col, cmp.op, coerce(cmp.values[0]))


def date_match(col, cmp: Compare, now: datetime, *, future: bool):
    if cmp.op is Op.NE:
        matched = date_match(col, replace(cmp, op=Op.MATCH), now, future=future)
        return or_(col.is_(None), negate(matched))
    raw = cmp.values[0]
    instant = moment(raw, cmp.start, cmp.end)
    try:
        end = instant + _ONE_DAY
        span = now - instant
        boundary = now + span if future else now - span
    except OverflowError as exc:
        msg = f"{raw!r} is out of range."
        raise QuerySyntaxError(msg, cmp.start, cmp.end) from exc
    if not is_relative(raw):
        if cmp.op in (Op.MATCH, Op.EQ):
            return and_(col >= instant, col < end)
        return threshold(col, cmp.op, instant)
    if cmp.op in (Op.MATCH, Op.EQ):
        return col <= boundary if future else col >= boundary
    op = cmp.op if future else _FLIPPED.get(cmp.op, cmp.op)
    return threshold(col, op, boundary)


def array_elements(col, name: str):
    """A JSON array column's elements, joined LATERAL on true."""
    return (
        func.jsonb_array_elements_text(cast(col, JSONB))
        .table_valued("value")
        .lateral(name)
    )


def element_counts(rows, col, *keys, distinct: bool = True):
    """Rows per array element, or occurrences without `distinct`; equal arrays are grouped first."""
    held = cast(col, Text).label("held")
    grouped = (
        rows.with_only_columns(*keys, held, func.count().label("n"))
        .group_by(*keys, held)
        .order_by(None)
        .subquery("arrays")
    )
    elements = func.jsonb_array_elements_text(cast(grouped.c.held, JSONB)).table_valued(
        "value"
    )
    picked = select(elements.c.value)
    element = (picked.distinct() if distinct else picked).lateral("element")
    outer = [grouped.c[key.key] for key in keys]
    return (
        select(
            *outer,
            element.c.value.label("value"),
            cast(func.sum(grouped.c.n), BigInteger).label("n"),
        )
        .select_from(grouped)
        .join(element, true())
        .group_by(*outer, element.c.value)
    )


def _as_jsonb(value):
    return value if isinstance(value.type, JSONB) else cast(value, JSONB)


def json_has_any(value, items):
    """The JSON array holds any of the items, as the `?|` operator."""
    if isinstance(items, (list, tuple, set, frozenset)):
        items = pg_array(list(items))
    return _as_jsonb(value).has_any(items)


def json_has(value, key):
    """The JSON array holds the key, as the `?` operator."""
    return _as_jsonb(value).has_key(key)


def json_array_match(col, cmp: Compare):
    if cmp.op is Op.EQ:
        return json_has_any(col, list(cmp.values))
    if cmp.op in (Op.RE, Op.NRE):
        element = (
            func.jsonb_array_elements_text(cast(col, JSONB))
            .table_valued("value")
            .alias("element")
        )
        found = exists(
            select(1)
            .select_from(element)
            .where(or_(*[element.c.value.op("~*")(v) for v in cmp.values]))
        )
        return negate(found) if cmp.op is Op.NRE else found
    text = cast(col, Text)
    matched = or_(*[text.ilike(like(v), escape="\\") for v in cmp.values])
    if not any(v.lower() in _EMPTY_ARRAY for v in cmp.values):
        matched = and_(text != _EMPTY_ARRAY, matched)
    return negate(matched) if cmp.op is Op.NE else matched


def tri_state(cmp: Compare) -> bool | None:
    if len(cmp.values) != 1:
        return None
    value = cmp.values[0].lower()
    if value in _TRUTHY:
        return True
    return False if value in _FALSY else None


def address_match(column, inet, cmp: Compare):
    branches = []
    for raw in cmp.values:
        cidr = network(raw)
        if cidr is not None:
            branches.append(inet.op("<<=")(cast(literal(str(cidr)), INET)))
        elif cmp.op is Op.EQ or IPV4_RE.match(raw):
            branches.append(column == raw)
        else:
            branches.append(column.ilike(like(raw), escape="\\"))
    matched = or_(*branches)
    return negate(matched) if cmp.op is Op.NE else matched


def cdn_match(name, flag, cmp: Compare):
    state = tri_state(cmp)
    if state is None:
        return trigram_match(name, cmp)
    matched = flag.is_(state)
    return negate(matched) if cmp.op in NEGATIVE else matched


def int_coerce(cmp: Compare):
    def coerce(raw: str) -> int:
        return int(scaled_number(raw, FieldType.NUMBER, cmp.start, cmp.end))

    return coerce


def float_coerce(cmp: Compare):
    def coerce(raw: str) -> float:
        try:
            return float(raw)
        except ValueError as exc:
            msg = f"{raw!r} is not a number."
            raise QuerySyntaxError(msg, cmp.start, cmp.end) from exc

    return coerce


def scaled_coerce(cmp: Compare, kind: FieldType):
    def coerce(raw: str) -> float:
        return scaled_number(raw, kind, cmp.start, cmp.end)

    return coerce
