from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.services.ask import engine_details as service
from shared.definitions.ai import AIFeatureKey, AITask
from shared.enums.instance import AIProvider
from shared.models.ask import EngineDetailsRequest
from shared.services.ai import AIError
from shared.services.ai.config import AIConfig

pytestmark = pytest.mark.api

CFG = AIConfig(
    provider=AIProvider.OPENAI.value,
    api_key="fake",
    model="test-model",
    features={AIFeatureKey.ASK.value: True},
)
REQUEST = EngineDetailsRequest(
    provider=CFG.provider, model=CFG.model, text="Review public certificates."
)


@pytest.fixture
def provider(monkeypatch):
    @asynccontextmanager
    async def session():
        yield None

    monkeypatch.setattr(service, "async_db_session", session)
    monkeypatch.setattr(service, "load_config_async", AsyncMock(return_value=CFG))
    monkeypatch.setattr(service.limits, "exceeded", AsyncMock(return_value=False))
    monkeypatch.setattr(service.budget, "over_daily", AsyncMock(return_value=False))
    payload = {"topics": ["certificate expiry"], "scope": "public"}
    call = Mock(return_value=SimpleNamespace(text=json.dumps(payload)))
    monkeypatch.setattr(service, "complete", call)
    return call


async def test_suggestion_only_contains_inventory_labels(provider):
    data = REQUEST.model_copy(
        update={
            "text": "Review public certificates. password=private123 https://example.org/?example=private456"
        }
    )
    details = await service.suggest_details(data, uuid.uuid4())
    assert details.model_dump() == {
        "name": "Certificate expiry · Public",
        "description": "Review certificate expiry dates for public services.",
    }
    args = provider.call_args.kwargs
    assert args["task"] == AITask.ASK_ENGINE_DETAILS.value
    assert "private123" not in args["prompt"]
    assert "private456" not in args["prompt"]
    assert "Review public certificates." in args["prompt"]


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "null",
        '{"topics":[],"scope":""}',
        '{"topics":["web inventory","web inventory"],"scope":""}',
        '{"topics":[{}],"scope":""}',
        '{"topics":["web inventory"],"scope":"unknown"}',
        '{"topics":["web inventory"],"scope":"","stages":{}}',
        '{"topics":["arbitrary text"],"scope":""}',
    ],
)
def test_invalid_reply(text):
    assert service._details(text) is None


def test_empty_prompt_and_additional_fields():
    for changes in ({"text": "  "}, {"yaml_source": "example"}):
        with pytest.raises(ValidationError):
            EngineDetailsRequest.model_validate({**REQUEST.model_dump(), **changes})


@pytest.mark.parametrize("block", ["disabled", "model", "provider", "minute", "day"])
async def test_no_call_when_unavailable_or_destination_changed(provider, block):
    data = REQUEST
    if block == "disabled":
        service.load_config_async.return_value = None
    if block in {"model", "provider"}:
        data = REQUEST.model_copy(update={block: "changed"})
    service.limits.exceeded.return_value = block == "minute"
    service.budget.over_daily.return_value = block == "day"
    with pytest.raises(HTTPException) as exc:
        await service.suggest_details(data, uuid.uuid4())
    assert exc.value.status_code == (429 if block in {"minute", "day"} else 409)
    provider.assert_not_called()


async def test_provider_errors_stay_private(provider):
    provider.side_effect = AIError("provider detail")
    with pytest.raises(HTTPException) as exc:
        await service.suggest_details(REQUEST, uuid.uuid4())
    assert exc.value.status_code == 502
    assert "provider detail" not in exc.value.detail
