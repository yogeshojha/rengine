from __future__ import annotations

from datetime import timedelta

import pytest
from redis.exceptions import WatchError

from shared.definitions.toolbox import RunStatus
from shared.utils.datetime import utc_now
from toolbox import store
from toolbox.runner import QUEUE_DEADLINE_SECONDS, fail

USER = "user-1"


class _Pipe:
    def __init__(self, client: _Client) -> None:
        self.client = client
        self.queued: list[tuple[str, str]] = []

    def __enter__(self) -> _Pipe:
        return self

    def __exit__(self, *_exc) -> None:
        return None

    def watch(self, key: str) -> None:
        self.watched = self.client.values.get(key)

    def get(self, key: str) -> str | None:
        return self.client.values.get(key)

    def multi(self) -> None:
        if self.client.before_exec:
            self.client.before_exec()

    def set(self, key: str, value: str, **_kw) -> None:
        self.queued.append((key, value))

    def execute(self) -> None:
        for key, value in self.queued:
            if self.client.values.get(key) != self.watched:
                raise WatchError
            self.client.values[key] = value


class _AsyncPipe(_Pipe):
    async def __aenter__(self) -> _AsyncPipe:
        return self

    async def __aexit__(self, *_exc) -> None:
        return None

    async def watch(self, key: str) -> None:
        super().watch(key)

    async def get(self, key: str) -> str | None:
        return super().get(key)

    async def execute(self) -> None:
        super().execute()


class _Client:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.before_exec = None

    def get(self, key: str) -> str | None:
        return self.values.get(key)

    def set(self, key: str, value: str, **_kw) -> None:
        self.values[key] = value

    def pipeline(self) -> _Pipe:
        return _Pipe(self)


class _AsyncClient(_Client):
    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    def pipeline(self) -> _AsyncPipe:
        return _AsyncPipe(self)


@pytest.fixture
def client(monkeypatch) -> _Client:
    fake = _Client()
    monkeypatch.setattr(store, "sync_client", lambda: fake)
    return fake


@pytest.fixture
def api_client(monkeypatch) -> _AsyncClient:
    fake = _AsyncClient()
    monkeypatch.setattr(store, "async_client", lambda: fake)
    return fake


def _put(client: _Client, run) -> str:
    key = store.RUN_KEY.format(user_id=USER, run_id=run.id)
    client.values[key] = run.model_dump_json()
    return key


def _queued():
    return store.new_run(
        tool="http_probe",
        title="HTTP probe",
        label="example.com",
        payload={},
        status=RunStatus.QUEUED.value,
    )


def _stale():
    run = _queued()
    run.queued_at = (
        utc_now() - timedelta(seconds=QUEUE_DEADLINE_SECONDS + 1)
    ).isoformat()
    return run


def _status(client: _Client, key: str) -> str:
    return store._load(client.values[key]).status


# ---------- worker claim ----------


def test_a_queued_run_is_claimed(client):
    run = _queued()
    key = _put(client, run)
    claimed = store.mark_running(USER, run.id)
    assert claimed is not None
    assert claimed.status == RunStatus.RUNNING.value
    assert _status(client, key) == RunStatus.RUNNING.value


def test_a_run_failed_by_the_deadline_is_not_run(client):
    run = fail(_queued(), "No worker accepted this run.")
    key = _put(client, run)
    assert store.mark_running(USER, run.id) is None
    assert _status(client, key) == RunStatus.FAILED.value


def test_a_run_failed_while_it_was_claimed_is_not_run(client):
    run = _queued()
    key = _put(client, run)

    def expire() -> None:
        client.values[key] = fail(
            _queued(), "No worker accepted this run."
        ).model_dump_json()

    client.before_exec = expire
    assert store.mark_running(USER, run.id) is None
    assert _status(client, key) == RunStatus.FAILED.value


def test_a_missing_run_is_not_run(client):
    assert store.mark_running(USER, "gone") is None


# ---------- deadline verdict ----------


async def test_a_stale_queued_run_is_stored_failed(api_client):
    run = _stale()
    key = _put(api_client, run)
    seen = await store.expire_run(USER, store._load(api_client.values[key]))
    assert seen.status == RunStatus.FAILED.value
    assert _status(api_client, key) == RunStatus.FAILED.value


async def test_a_run_claimed_before_the_verdict_keeps_running(api_client):
    run = _stale()
    key = _put(api_client, run)
    read = store._load(api_client.values[key])
    run.status = RunStatus.RUNNING.value
    run.started_at = utc_now().isoformat()
    _put(api_client, run)
    seen = await store.expire_run(USER, read)
    assert seen.status == RunStatus.RUNNING.value
    assert _status(api_client, key) == RunStatus.RUNNING.value


async def test_a_run_claimed_during_the_verdict_keeps_running(api_client):
    run = _stale()
    key = _put(api_client, run)

    def claim() -> None:
        run.status = RunStatus.RUNNING.value
        run.started_at = utc_now().isoformat()
        api_client.values[key] = run.model_dump_json()

    api_client.before_exec = claim
    seen = await store.expire_run(USER, store._load(api_client.values[key]))
    assert seen.status == RunStatus.RUNNING.value
    assert _status(api_client, key) == RunStatus.RUNNING.value


async def test_a_fresh_queued_run_is_not_written(api_client):
    run = _queued()
    key = _put(api_client, run)
    before = api_client.values[key]
    seen = await store.expire_run(USER, store._load(before))
    assert seen.status == RunStatus.QUEUED.value
    assert api_client.values[key] == before
