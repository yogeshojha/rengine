"""Run records, held in Redis with a TTL."""

from __future__ import annotations

import json
import uuid

from redis.exceptions import WatchError

from shared.definitions.toolbox import (
    RUN_TTL_SECONDS,
    RUNS_KEPT,
    RUNS_PER_MINUTE,
    RunStatus,
    ToolRunRead,
)
from shared.logging import get_logger
from shared.redis import async_client, sync_client
from shared.utils.datetime import utc_now
from toolbox.runner import expire

logger = get_logger(__name__)

RUN_KEY = "toolbox:run:{user_id}:{run_id}"
INDEX_KEY = "toolbox:runs:{user_id}"
RATE_KEY = "toolbox:rate:{user_id}"


def new_run(
    *,
    tool: str,
    title: str,
    label: str,
    payload: dict,
    status: str,
    project_id: uuid.UUID | None = None,
) -> ToolRunRead:
    return ToolRunRead(
        id=str(uuid.uuid4()),
        tool=tool,
        title=title,
        label=label,
        input=payload,
        status=status,
        project_id=str(project_id) if project_id else None,
        queued_at=utc_now().isoformat(),
    )


def _dump(run: ToolRunRead) -> str:
    return run.model_dump_json()


def _load(raw: str | None) -> ToolRunRead | None:
    if not raw:
        return None
    try:
        return ToolRunRead.model_validate(json.loads(raw))
    except (ValueError, TypeError):
        return None


async def save(user_id: uuid.UUID, run: ToolRunRead) -> None:
    key = RUN_KEY.format(user_id=user_id, run_id=run.id)
    index = INDEX_KEY.format(user_id=user_id)
    try:
        redis = async_client()
        pipe = redis.pipeline(transaction=False)
        pipe.set(key, _dump(run), ex=RUN_TTL_SECONDS)
        pipe.lrem(index, 0, run.id)
        pipe.lpush(index, run.id)
        pipe.ltrim(index, 0, RUNS_KEPT - 1)
        pipe.expire(index, RUN_TTL_SECONDS)
        await pipe.execute()
    except Exception as exc:
        logger.debug("toolbox run not stored", error=str(exc))


async def get(user_id: uuid.UUID, run_id: str) -> ToolRunRead | None:
    try:
        raw = await async_client().get(RUN_KEY.format(user_id=user_id, run_id=run_id))
    except Exception as exc:
        logger.debug("toolbox run unavailable", error=str(exc))
        return None
    return _load(raw)


async def expire_run(user_id: uuid.UUID, run: ToolRunRead) -> ToolRunRead:
    """Persist the deadline verdict only while the stored status is unchanged."""
    read = run.status
    verdict = expire(run)
    if verdict.status == read:
        return verdict
    key = RUN_KEY.format(user_id=user_id, run_id=run.id)
    try:
        async with async_client().pipeline() as pipe:
            await pipe.watch(key)
            stored = _load(await pipe.get(key))
            if stored is None:
                return verdict
            if stored.status != read:
                return stored
            pipe.multi()
            pipe.set(key, _dump(verdict), ex=RUN_TTL_SECONDS, xx=True)
            await pipe.execute()
    except WatchError:
        return await get(user_id, run.id) or verdict
    except Exception as exc:
        logger.debug("toolbox run verdict not stored", error=str(exc))
    return verdict


async def recent(user_id: uuid.UUID) -> list[ToolRunRead]:
    index = INDEX_KEY.format(user_id=user_id)
    try:
        redis = async_client()
        ids = await redis.lrange(index, 0, RUNS_KEPT - 1)
        if not ids:
            return []
        rows = await redis.mget(
            [RUN_KEY.format(user_id=user_id, run_id=i) for i in ids]
        )
    except Exception as exc:
        logger.debug("toolbox history unavailable", error=str(exc))
        return []
    runs = [_load(raw) for raw in rows]
    return [r for r in runs if r is not None]


async def clear(user_id: uuid.UUID) -> int:
    index = INDEX_KEY.format(user_id=user_id)
    try:
        redis = async_client()
        ids = await redis.lrange(index, 0, -1)
        keys = [RUN_KEY.format(user_id=user_id, run_id=i) for i in ids]
        if keys:
            await redis.delete(*keys)
        await redis.delete(index)
    except Exception as exc:
        logger.debug("toolbox history not cleared", error=str(exc))
        return 0
    return len(ids)


async def within_rate(user_id: uuid.UUID) -> bool:
    """Fail-open per-user throughput guard."""
    key = RATE_KEY.format(user_id=user_id)
    try:
        redis = async_client()
        pipe = redis.pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, 60, nx=True)
        count, _ = await pipe.execute()
    except Exception as exc:
        logger.debug("toolbox rate guard unavailable", error=str(exc))
        return True
    return int(count) <= RUNS_PER_MINUTE


def get_sync(user_id: str, run_id: str) -> ToolRunRead | None:
    try:
        raw = sync_client().get(RUN_KEY.format(user_id=user_id, run_id=run_id))
    except Exception as exc:
        logger.debug("toolbox run unavailable", error=str(exc))
        return None
    return _load(raw)


def save_sync(user_id: str, run: ToolRunRead) -> None:
    key = RUN_KEY.format(user_id=user_id, run_id=run.id)
    try:
        sync_client().set(key, _dump(run), ex=RUN_TTL_SECONDS, xx=True)
    except Exception as exc:
        logger.debug("toolbox run not stored", error=str(exc))


def mark_running(user_id: str, run_id: str) -> ToolRunRead | None:
    """Mark a queued run running, or None when it is gone or no longer queued."""
    key = RUN_KEY.format(user_id=user_id, run_id=run_id)
    try:
        with sync_client().pipeline() as pipe:
            pipe.watch(key)
            run = _load(pipe.get(key))
            if run is None or run.status != RunStatus.QUEUED.value:
                return None
            run.status = RunStatus.RUNNING.value
            run.started_at = utc_now().isoformat()
            pipe.multi()
            pipe.set(key, _dump(run), ex=RUN_TTL_SECONDS, xx=True)
            pipe.execute()
    except WatchError:
        return None
    except Exception as exc:
        logger.debug("toolbox run not claimed", error=str(exc))
        return None
    return run
