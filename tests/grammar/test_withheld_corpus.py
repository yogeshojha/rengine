"""The text secret values are read from is not searched for a caller without them."""

from __future__ import annotations

import uuid

import pytest
from pydantic import BaseModel

from app.services.subdomain import SubdomainService
from app.services.vulnerability import VulnerabilityService
from shared.definitions.asset_query import HOST_QUERY, VULN_QUERY
from shared.definitions.features import SECRETS_MASKED
from shared.models.subdomain import SubdomainFilter
from shared.models.vulnerability import VulnerabilityFilter
from shared.services.asset_query import QueryScope, QuerySyntaxError, lead_cache
from shared.services.asset_query.parser import parse_query
from shared.services.asset_query.walk import free_text_fields
from shared.services.asset_query.withheld import (
    corpus_fields,
    refuse_withheld,
    values_withheld,
    withholding,
)

pytestmark = pytest.mark.grammar

WORD = "qzorbaflux"


def test_the_corpus_fields_are_the_stored_responses():
    assert corpus_fields(HOST_QUERY) == {"body", "header"}
    assert corpus_fields(VULN_QUERY) == {"extracted"}


@pytest.mark.parametrize(
    "query",
    [
        f"body:{WORD}",
        f"response:{WORD}",
        "header.x-api-key:abc",
        f"title:a or not body:{WORD}",
    ],
)
def test_a_withheld_caller_cannot_name_a_corpus_field(query):
    node = parse_query(query, HOST_QUERY)
    refuse_withheld(HOST_QUERY, node)
    with withholding(True), pytest.raises(QuerySyntaxError) as raised:
        refuse_withheld(HOST_QUERY, node)
    assert raised.value.message == SECRETS_MASKED


def test_free_text_leaves_the_corpus_out_while_withheld():
    assert {"body", "header"} <= set(free_text_fields(HOST_QUERY))
    with withholding(True):
        assert values_withheld()
        held = set(free_text_fields(HOST_QUERY))
        assert not held & {"body", "header"}
        assert "host" in held
        assert "extracted" not in free_text_fields(VULN_QUERY)
    assert not values_withheld()


async def _web(estate, q: str, *, withheld: bool = False):
    with withholding(withheld):
        return await SubdomainService(estate.session).search(
            estate.project_id, estate.scans["run"], SubdomainFilter(q=q, limit=5)
        )


async def test_a_body_search_is_refused_and_free_text_skips_the_body(estate, now):
    await estate.scan("example.com", "run", at=now)
    await estate.hosts("run", ["www.example.com"], at=now, status=200)
    await estate.assets(
        "run", ["www.example.com"], at=now, body=f"welcome to www {WORD} page"
    )

    held = await _web(estate, f"body:{WORD}")
    assert held.error is None, held.error
    assert held.total == 1
    refused = await _web(estate, f"body:{WORD}", withheld=True)
    assert refused.error is not None
    assert refused.error.message == SECRETS_MASKED

    assert (await _web(estate, WORD)).total == 1
    hidden = await _web(estate, WORD, withheld=True)
    assert hidden.error is None
    assert hidden.total == 0

    named = await _web(estate, "www", withheld=True)
    assert named.total == 1
    assert all(m.field not in {"body", "header"} for m in named.items[0].matched_in)


async def test_an_extracted_search_is_refused_while_withheld(estate, now):
    scan_id = await estate.scan("example.com", "run", at=now)
    scope = QueryScope((scan_id,), project_id=estate.project_id)
    service = VulnerabilityService(estate.session)
    assert (
        await service.search(scope, VulnerabilityFilter(q="extracted:a"))
    ).error is None
    with withholding(True):
        page = await service.search(scope, VulnerabilityFilter(q="extracted:a"))
    assert page.error is not None
    assert page.error.message == SECRETS_MASKED


class _Row(BaseModel):
    n: int = 0


async def test_a_withheld_caller_reads_its_own_cache_entries(monkeypatch):
    keys: list[str] = []

    async def settled(_session, _scans):
        return True, []

    async def revisions(_targets):
        return []

    async def read(key, _model, _name):
        keys.append(key)

    async def claim(_key, _name):
        return "token"

    async def ignore(*_args):
        return None

    monkeypatch.setattr(lead_cache, "_settled", settled)
    monkeypatch.setattr(lead_cache, "_revisions", revisions)
    monkeypatch.setattr(lead_cache, "_read", read)
    monkeypatch.setattr(lead_cache, "_claim", claim)
    monkeypatch.setattr(lead_cache, "_write", ignore)
    monkeypatch.setattr(lead_cache, "_release", ignore)

    async def build():
        return _Row()

    scans = (uuid.uuid4(),)
    for withheld in (False, True, False):
        with withholding(withheld):
            await lead_cache.cached(
                None, name="probe", scans=scans, facets="f", model=_Row, build=build
            )
    shown, masked, again = keys
    assert shown == again
    assert masked != shown
