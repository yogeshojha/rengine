"""The OpenAPI document: kebab-case tags, sentence-case summaries, the routes' operation ids."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI, WebSocket

from app.api.deps import served_routes
from app.api.openapi import ACRONYMS, install, summarize, summary
from app.config import API_V1_PREFIX
from app.main import app

pytestmark = pytest.mark.api

KEBAB = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MIN_UNWRITTEN = 100


def _operations() -> Iterator[tuple[Any, dict[str, Any]]]:
    paths = app.openapi()["paths"]
    for route in served_routes(app):
        if not route.include_in_schema:
            continue
        for method in route.methods:
            yield route, paths[route.path_format][method.lower()]


def test_every_tag_is_kebab_case():
    tags = {tag for _, operation in _operations() for tag in operation.get("tags", ())}
    assert tags
    assert [tag for tag in sorted(tags) if not KEBAB.fullmatch(tag)] == []


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("mcp_calls", "MCP calls"),
        ("update_mcp", "Update MCP"),
        ("create_mcp_token", "Create MCP token"),
        ("get_current_user_info", "Get current user info"),
        ("list_api_keys", "List API keys"),
        ("list_cves", "List CVEs"),
        ("list_matching_target_ids", "List matching target IDs"),
        ("setup_2fa", "Setup 2FA"),
        ("refresh_target_whois", "Refresh target WHOIS"),
        ("import_targets_csv", "Import targets CSV"),
        ("ip_search_tabs", "IP search tabs"),
    ],
)
def test_a_route_name_reads_as_a_sentence(name, expected):
    assert summary(name) == expected


def test_an_operation_without_a_written_summary_takes_its_route_name():
    unwritten = 0
    for route, operation in _operations():
        if route.summary:
            assert operation["summary"] == route.summary
        else:
            assert operation["summary"] == summary(route.name)
            unwritten += 1
    assert unwritten >= MIN_UNWRITTEN


@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("get", "/oast", "Out-of-band testing settings"),
        ("patch", "/oast", "Update the out-of-band testing settings"),
        ("post", "/oast/reset", "Reset the out-of-band testing settings"),
        ("post", "/oast/test", "Test the callback server"),
        ("get", "/auth/2fa/status", "Two-factor authentication status"),
        ("post", "/auth/2fa/setup", "Start two-factor authentication setup"),
        ("post", "/auth/2fa/verify", "Enable two-factor authentication"),
        ("post", "/auth/2fa/disable", "Disable two-factor authentication"),
        ("post", "/auth/2fa/login", "Log in with a two-factor code"),
    ],
)
def test_out_of_band_and_two_factor_routes_carry_the_interface_names(
    method, path, expected
):
    operation = app.openapi()["paths"][API_V1_PREFIX + path][method]
    assert operation["summary"] == expected


@pytest.mark.parametrize(
    ("route", "name"), [("/auth/login", "Log in"), ("/auth/logout", "Log out")]
)
def test_the_session_routes_carry_the_interface_names(route, name):
    operation = app.openapi()["paths"][API_V1_PREFIX + route]["post"]
    assert operation["summary"] == name


@pytest.mark.parametrize("tag", ["out-of-band-testing", "two-factor"])
def test_every_route_of_the_tag_has_a_written_summary(tag):
    tagged = [route for route, op in _operations() if tag in op.get("tags", ())]
    assert tagged
    assert [route.name for route in tagged if not route.summary] == []


def test_no_summary_writes_an_acronym_in_lower_case():
    for _, operation in _operations():
        words = re.findall(r"[A-Za-z0-9]+", operation["summary"])
        lowered = [w for w in words if w.lower() in ACRONYMS and w != w.upper()]
        assert not lowered, operation["summary"]


def test_operation_ids_are_the_routes():
    for route, operation in _operations():
        assert operation["operationId"] == (route.operation_id or route.unique_id)


def _small() -> FastAPI:
    small = FastAPI()

    @small.get("/api-keys")
    def list_api_keys(): ...

    return small


def test_a_built_document_is_summarized_once(monkeypatch):
    small = _small()
    install(small)
    seen = []

    def counted(served, document):
        seen.append(document)
        summarize(served, document)

    monkeypatch.setattr("app.api.openapi.summarize", counted)
    first = small.openapi()
    assert small.openapi() is first
    small.openapi_schema = None
    second = small.openapi()
    assert small.openapi() is second
    assert len(seen) == 2
    assert seen[0] is first
    assert seen[1] is second
    assert second["paths"]["/api-keys"]["get"]["summary"] == "List API keys"


def test_a_route_outside_the_document_is_skipped():
    small = _small()

    @small.websocket("/stream")
    async def stream(socket: WebSocket): ...

    install(small)
    assert list(small.openapi()["paths"]) == ["/api-keys"]
