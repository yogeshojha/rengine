"""OpenAPI summaries for operations whose route declares none."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

from app.api.deps import served_routes

ACRONYMS: frozenset[str] = frozenset(
    {
        "2fa",
        "ai",
        "api",
        "bgp",
        "csv",
        "cve",
        "dns",
        "id",
        "ip",
        "json",
        "mcp",
        "ns",
        "oast",
        "pdf",
        "sse",
        "url",
        "whois",
    }
)


def _cased(word: str) -> str:
    if word in ACRONYMS:
        return word.upper()
    if word.endswith("s") and word[:-1] in ACRONYMS:
        return f"{word[:-1].upper()}s"
    return word


def summary(name: str) -> str:
    """A route name in sentence case, acronyms in capitals."""
    text = " ".join(_cased(word) for word in name.lower().split("_") if word)
    return text[:1].upper() + text[1:]


def summarize(app: FastAPI, document: dict[str, Any]) -> None:
    """Write a summary on each operation whose route declares none."""
    paths = document.get("paths", {})
    for route in served_routes(app):
        written = getattr(route, "summary", None)
        if written or not getattr(route, "include_in_schema", False):
            continue
        for method in route.methods or ():
            operation = paths.get(route.path_format, {}).get(method.lower())
            if operation is not None:
                operation["summary"] = summary(route.name)


def install(app: FastAPI) -> None:
    """Pass each OpenAPI document the app builds through `summarize` once."""
    build = app.openapi
    done: dict[str, Any] | None = None

    def document() -> dict[str, Any]:
        nonlocal done
        found = build()
        if found is not done:
            summarize(app, found)
            done = found
        return found

    app.openapi = document
