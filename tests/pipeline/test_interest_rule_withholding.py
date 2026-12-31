from __future__ import annotations

import uuid

import pytest

from app.services.interest import InterestReadService
from interest.context import InterestContext
from interest.providers.rules import provider as rules
from shared.definitions.features import DEFAULT_FEATURES, Feature
from shared.definitions.interest import InterestKind
from shared.models.interest import InterestRule, InterestRuleCreate, InterestRuleUpdate
from shared.models.scan import Scan
from shared.models.user import User

pytestmark = pytest.mark.pipeline

WORD = "qzorbaflux"
HOST = "www.example.com"


async def _user(session, *, secrets: bool) -> User:
    tag = uuid.uuid4().hex[:8]
    features = [str(f) for f in DEFAULT_FEATURES if secrets or f != Feature.SECRETS]
    user = User(
        username=f"u{tag}",
        email=f"u{tag}@test.local",
        hashed_password="x",
        features=features,
    )
    session.add(user)
    await session.flush()
    return user


async def _stored_response(estate, now) -> None:
    await estate.scan("example.com", "run", at=now)
    await estate.hosts("run", [HOST], at=now, status=200)
    await estate.assets("run", [HOST], at=now, body=f"api_key={WORD}")


def _rule(query: str, **fields) -> InterestRule:
    return InterestRule(
        name=query, query=query, kind=InterestKind.ADMIN_INTERFACE.value, **fields
    )


async def _matched(estate, rule: InterestRule) -> list[str]:
    def run(session) -> list[str]:
        ctx = InterestContext(
            session=session, scan=session.get(Scan, estate.scans["run"]), rules=[rule]
        )
        return [signal.host for signal in rules.RulesProvider().evaluate(ctx)]

    return await estate.session.run_sync(run)


async def test_a_rule_reads_stored_responses_for_an_editor_with_secret_values(
    estate, now
):
    await _stored_response(estate, now)
    reader = await _user(estate.session, secrets=True)

    assert await _matched(estate, _rule(WORD, edited_by=reader.id)) == [HOST]
    assert await _matched(estate, _rule(f"body:{WORD}", edited_by=reader.id)) == [HOST]


async def test_a_rule_skips_stored_responses_for_an_editor_without_secret_values(
    estate, now
):
    await _stored_response(estate, now)
    masked = await _user(estate.session, secrets=False)

    assert await _matched(estate, _rule(WORD, edited_by=masked.id)) == []
    assert await _matched(estate, _rule(f"body:{WORD}", edited_by=masked.id)) == []
    assert await _matched(estate, _rule("www", edited_by=masked.id)) == [HOST]


async def test_a_rule_with_no_editor_skips_stored_responses(estate, now):
    await _stored_response(estate, now)

    assert await _matched(estate, _rule(WORD)) == []
    assert await _matched(estate, _rule(WORD, builtin=True)) == [HOST]


async def test_the_restriction_follows_the_editors_features(estate, now):
    await _stored_response(estate, now)
    editor = await _user(estate.session, secrets=True)
    rule = _rule(WORD, edited_by=editor.id)
    assert await _matched(estate, rule) == [HOST]

    editor.features = [f for f in editor.features if f != Feature.SECRETS]
    await estate.session.flush()
    assert await _matched(estate, rule) == []


async def test_a_matcher_change_records_its_editor(estate, flush_only):
    author = await _user(flush_only, secrets=True)
    editor = await _user(flush_only, secrets=False)
    service = InterestReadService(flush_only)
    created = await service.create(
        InterestRuleCreate(
            name="keys", query=WORD, kind=InterestKind.ADMIN_INTERFACE.value
        ),
        estate.project_id,
        author.id,
    )
    rule = await flush_only.get(InterestRule, created.id)
    assert rule.edited_by == author.id

    await service.update(
        rule.id, InterestRuleUpdate(name="renamed"), estate.project_id, editor.id
    )
    assert rule.edited_by == author.id

    await service.update(
        rule.id, InterestRuleUpdate(query="zqk"), estate.project_id, editor.id
    )
    assert rule.edited_by == editor.id
