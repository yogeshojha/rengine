"""The stored text secret values are read from, withheld from a caller without them."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from shared.definitions.asset_query import QueryRegistry
from shared.definitions.features import SECRETS_MASKED

from .ast import Compare, Node, QuerySyntaxError, walk

_WITHHELD: ContextVar[bool] = ContextVar("secret_values_withheld", default=False)

# the cache partition of a caller without Secret values
CACHE_MARK = "withheld"


def values_withheld() -> bool:
    return _WITHHELD.get()


def withhold_values(on: bool) -> None:
    """Withhold secret values for the rest of this request."""
    _WITHHELD.set(on)


@contextmanager
def withholding(on: bool) -> Iterator[None]:
    token = _WITHHELD.set(on)
    try:
        yield
    finally:
        _WITHHELD.reset(token)


def corpus_fields(registry: QueryRegistry) -> frozenset[str]:
    return frozenset(spec.name for spec in registry.fields if spec.secret_corpus)


def searchable(registry: QueryRegistry, names: tuple[str, ...]) -> tuple[str, ...]:
    """The free-text fields the caller may search."""
    if not values_withheld():
        return names
    hidden = corpus_fields(registry)
    return tuple(name for name in names if name not in hidden)


def refuse_withheld(registry: QueryRegistry, node: Node | None) -> None:
    """Refuse a search of the text secret values are read from."""
    if node is None or not values_withheld():
        return
    hidden = corpus_fields(registry)
    for item, _ in walk(node):
        if isinstance(item, Compare) and item.name in hidden:
            raise QuerySyntaxError(SECRETS_MASKED, item.start, item.end)
