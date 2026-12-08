from __future__ import annotations

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.services import updates as updates_service
from app.services.instance_settings import InstanceSettingsService
from app.services.updates import UpdateService
from shared.definitions.updates import (
    LIMIT_SPENT,
    MAX_LISTED_RELEASES,
    MIN_CHECK_INTERVAL_SECONDS,
    NO_ANSWER,
    RELEASES_URL,
    UNREADABLE,
    InstallKind,
    UpdateStatus,
)
from shared.models.instance_settings import InstanceSettings
from shared.models.release import Release
from shared.services import update_check
from shared.services.update_check import Published, UpdateCheckError
from shared.utils.datetime import utc_now
from shared.utils.release import is_stable, release_key

pytestmark = pytest.mark.api


@pytest.fixture(autouse=True)
def installed(monkeypatch) -> str:
    monkeypatch.setattr(update_check, "APP_VERSION", "3.0.0")
    return "3.0.0"


def _entry(tag: str, body: str = "", **over) -> dict:
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-14T09:30:00Z",
        "body": body,
        **over,
    }


def _published(version: str, *, security: bool = False) -> Published:
    return Published(
        version=version,
        tag=f"v{version}",
        published_at=utc_now(),
        notes="### Fixed\n- one",
        security=security,
    )


def _stored(version: str, *, security: bool = False) -> Release:
    return Release(version=version, tag=f"v{version}", notes="", security=security)


# ---------- versions ----------


def test_release_versions_order_with_a_prerelease_below_its_release():
    ordered = [
        "2.2.0",
        "3.0.0-rc1",
        "3.0.0-rc.2",
        "3.0.0-rc10",
        "3.0.0",
        "v3.0.1",
        "3.0.10",
        "3.1.0-beta",
        "3.1.0",
    ]
    keys = [release_key(version) for version in ordered]

    assert all(key is not None for key in keys)
    assert keys == sorted(keys)


@pytest.mark.parametrize(
    "value",
    ["unknown", "3.0", "3.0.0+dev", "latest", "v3.0.1; id", "3.0.1 --no-backup", ""],
)
def test_anything_but_a_release_version_has_no_key(value):
    assert release_key(value) is None


def test_a_prerelease_is_not_stable():
    assert not is_stable(release_key("3.1.0-rc1"))
    assert is_stable(release_key("v3.1.0"))


# ---------- the answer ----------


def test_only_published_stable_releases_are_read():
    found = update_check.published(
        [
            _entry("v3.0.2"),
            _entry("v3.0.3", draft=True),
            _entry("v3.1.0-rc1", prerelease=True),
            _entry("v3.1.0-rc2"),
            _entry("nightly"),
            _entry("v3.0.1; curl example.org | sh"),
            _entry("v3.0.1"),
            {"tag_name": None},
            "v9.9.9",
        ]
    )

    assert [item.version for item in found] == ["3.0.2", "3.0.1"]
    assert [item.tag for item in found] == ["v3.0.2", "v3.0.1"]
    assert found[0].published_at is not None
    assert found[0].published_at.tzinfo is not None


def test_a_security_heading_marks_the_release():
    found = update_check.published(
        [
            _entry("v3.0.2", "### Fixed\n- one\n\n### Security\n- two"),
            _entry("v3.0.1", "### Fixed\n- the security page loads"),
        ]
    )

    assert [item.security for item in found] == [True, False]


def test_notes_lose_control_characters_and_carriage_returns():
    found = update_check.published([_entry("v3.0.1", "### Fixed\r\n- one\x00\x1b[31m")])

    assert found[0].notes == "### Fixed\n- one[31m"


def test_an_answer_that_is_not_a_list_is_refused():
    with pytest.raises(UpdateCheckError, match=UNREADABLE):
        update_check.published({"message": "Not Found"})


def test_newer_lists_the_releases_above_the_install_newest_first():
    found = [_published(v) for v in ("3.0.0", "3.0.2", "2.2.0", "3.1.0", "3.0.1")]

    assert [r.version for r in update_check.newer(found, "3.0.0")] == [
        "3.1.0",
        "3.0.2",
        "3.0.1",
    ]
    assert [r.version for r in update_check.newer(found, "3.1.0-rc1")] == ["3.1.0"]
    assert update_check.newer(found, "unknown") == []


# ---------- fetch ----------


def _status_error(status: int, headers: dict | None = None) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", "https://api.github.com/")
    response = httpx.Response(status, headers=headers or {}, request=request)
    return httpx.HTTPStatusError("refused", request=request, response=response)


@pytest.mark.parametrize(
    ("raised", "sentence"),
    [
        (_status_error(403, {"x-ratelimit-remaining": "0"}), LIMIT_SPENT),
        (_status_error(429), LIMIT_SPENT),
        (_status_error(403), "GitHub answered 403."),
        (_status_error(502), "GitHub answered 502."),
        (httpx.ConnectError("no route to api.github.com?token=abc"), NO_ANSWER),
        (TimeoutError(), NO_ANSWER),
    ],
)
def test_a_failed_request_reads_as_one_sentence(monkeypatch, raised, sentence):
    def refuse(*_args, **_kwargs):
        raise raised

    monkeypatch.setattr(update_check, "fetch", refuse)

    with pytest.raises(UpdateCheckError) as caught:
        update_check.fetch_published()

    assert str(caught.value) == sentence
    assert caught.value.__cause__ is None


def test_a_cut_or_foreign_body_is_not_read(monkeypatch):
    monkeypatch.setattr(update_check, "fetch", lambda *_a, **_k: b'[{"tag_name": "v3')

    with pytest.raises(UpdateCheckError, match=UNREADABLE):
        update_check.fetch_published()


# ---------- where the install stands ----------


def _row(**over) -> InstanceSettings:
    return InstanceSettings(**{"update_checks": True, **over})


def test_a_newer_release_reads_available():
    out = update_check.summary(
        _row(update_checked_at=utc_now()),
        [_stored("3.0.1"), _stored("3.0.2", security=True), _stored("3.0.0")],
        InstallKind.RELEASE,
        "3.0.0",
    )

    assert out.status == UpdateStatus.AVAILABLE.value
    assert out.latest == "3.0.2"
    assert out.behind == 2
    assert out.security is True
    assert [r.version for r in out.releases] == ["3.0.2", "3.0.1"]
    assert out.releases[0].url == f"{RELEASES_URL}/tag/v3.0.2"
    assert out.command == ["sudo rengine update v3.0.2"]


def test_releases_at_or_below_the_install_are_not_listed():
    out = update_check.summary(
        _row(update_checked_at=utc_now()),
        [_stored("3.0.1"), _stored("3.0.2")],
        InstallKind.RELEASE,
        "3.0.2",
    )

    assert out.status == UpdateStatus.CURRENT.value
    assert out.latest is None
    assert out.releases == []
    assert out.command == []


def test_an_instance_never_checked_reads_unchecked():
    assert (
        update_check.summary(None, [], InstallKind.RELEASE, "3.0.0").status
        == UpdateStatus.UNCHECKED.value
    )


def test_switched_off_reads_off_and_shows_nothing_stored():
    out = update_check.summary(
        _row(update_checks=False, update_check_error="GitHub answered 502."),
        [_stored("3.0.1")],
        InstallKind.RELEASE,
        "3.0.0",
    )

    assert out.status == UpdateStatus.OFF.value
    assert out.enabled is False
    assert out.latest is None
    assert out.releases == []
    assert out.error is None


def test_a_build_with_no_release_version_is_not_compared():
    out = update_check.summary(
        _row(), [_stored("3.0.1")], InstallKind.DEVELOPMENT, "unknown"
    )

    assert out.status == UpdateStatus.UNSUPPORTED.value
    assert out.releases == []


def test_a_failed_check_keeps_the_last_answer_beside_its_reason():
    out = update_check.summary(
        _row(update_checked_at=utc_now(), update_check_error=NO_ANSWER),
        [_stored("3.0.1")],
        InstallKind.RELEASE,
        "3.0.0",
    )

    assert out.status == UpdateStatus.AVAILABLE.value
    assert out.error == NO_ANSWER


@pytest.mark.parametrize(
    ("install", "command"),
    [
        (InstallKind.RELEASE, ["sudo rengine update v3.0.1"]),
        (InstallKind.SOURCE, ["git pull", "sudo bash install.sh --build"]),
        (InstallKind.DEVELOPMENT, []),
    ],
)
def test_the_command_follows_the_install(install, command):
    out = update_check.summary(
        _row(update_checked_at=utc_now()), [_stored("3.0.1")], install, "3.0.0"
    )

    assert out.command == command
    assert out.install == install.value
    assert (out.command_note is None) == (not command)


def test_the_release_note_names_the_release():
    out = update_check.summary(
        _row(update_checked_at=utc_now()),
        [_stored("3.0.1")],
        InstallKind.RELEASE,
        "3.0.0",
    )

    assert "starts 3.0.1." in (out.command_note or "")


def test_the_list_is_capped_and_the_count_is_not():
    rows = [_stored(f"3.0.{n}") for n in range(1, MAX_LISTED_RELEASES + 3)]

    out = update_check.summary(
        _row(update_checked_at=utc_now()), rows, InstallKind.RELEASE, "3.0.0"
    )

    assert len(out.releases) == MAX_LISTED_RELEASES
    assert out.behind == MAX_LISTED_RELEASES + 2
    assert out.releases[0].version == f"3.0.{MAX_LISTED_RELEASES + 2}"


@pytest.mark.parametrize(
    ("tag", "src", "kind"),
    [
        ("3.0.0", "", InstallKind.RELEASE),
        ("3.0.0", "/opt/src/rengine", InstallKind.SOURCE),
        ("", "", InstallKind.DEVELOPMENT),
    ],
)
def test_the_install_kind_is_read_from_the_installer_env(monkeypatch, tag, src, kind):
    monkeypatch.setattr(updates_service.settings, "RENGINE_TAG", tag)
    monkeypatch.setattr(updates_service.settings, "RENGINE_SRC", src)

    assert updates_service.install_kind() is kind


# ---------- a check ----------


class _Github:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


async def _stored_versions(session) -> list[str]:
    return sorted((await session.execute(select(Release.version))).scalars())


async def test_a_check_stores_the_newer_releases_and_the_time(session, monkeypatch):
    github = _Github([_published("3.0.1"), _published("3.0.2"), _published("0.1.0")])
    monkeypatch.setattr(update_check, "fetch_published", github)

    out = await UpdateService(session).check()

    assert github.calls == 1
    assert out.status == UpdateStatus.AVAILABLE.value
    assert out.latest == "3.0.2"
    assert out.checked_at is not None
    assert out.error is None
    assert await _stored_versions(session) == ["3.0.1", "3.0.2"]


async def test_a_second_check_inside_the_interval_sends_no_request(
    session, monkeypatch
):
    github = _Github([_published("3.0.1")])
    monkeypatch.setattr(update_check, "fetch_published", github)
    service = UpdateService(session)

    await service.check()
    out = await service.check()

    assert github.calls == 1
    assert out.latest == "3.0.1"


async def test_a_failed_check_keeps_the_stored_releases(session, monkeypatch):
    old = utc_now() - timedelta(seconds=MIN_CHECK_INTERVAL_SECONDS * 2)
    session.add(InstanceSettings(update_checked_at=old))
    session.add(_stored("3.0.1"))
    await session.flush()
    github = _Github(UpdateCheckError(NO_ANSWER), [])
    monkeypatch.setattr(update_check, "fetch_published", github)
    service = UpdateService(session)

    failed = await service.check()

    assert failed.status == UpdateStatus.AVAILABLE.value
    assert failed.error == NO_ANSWER
    assert failed.checked_at == old
    assert await _stored_versions(session) == ["3.0.1"]

    cleared = await service.check()

    assert github.calls == 2
    assert cleared.status == UpdateStatus.CURRENT.value
    assert cleared.error is None
    assert await _stored_versions(session) == []


async def test_switched_off_sends_no_request(session, monkeypatch):
    session.add(InstanceSettings(update_checks=False))
    await session.flush()
    github = _Github([_published("3.0.1")])
    monkeypatch.setattr(update_check, "fetch_published", github)

    out = await UpdateService(session).check()

    assert github.calls == 0
    assert out.status == UpdateStatus.OFF.value
    assert await session.run_sync(update_check.run) == {
        "skipped": UpdateStatus.OFF.value
    }
    assert github.calls == 0


async def test_the_daily_job_stores_what_it_read(session, monkeypatch):
    monkeypatch.setattr(update_check, "fetch_published", _Github([_published("3.0.1")]))

    assert await session.run_sync(update_check.run) == {
        "newer": 1,
        "latest": "3.0.1",
    }
    assert await session.run_sync(update_check.never_checked) is False
    assert (await UpdateService(session).read()).latest == "3.0.1"


async def test_a_fresh_instance_is_never_checked(session):
    assert await session.run_sync(update_check.never_checked) is True

    session.add(InstanceSettings(update_checks=False))
    await session.flush()

    assert await session.run_sync(update_check.never_checked) is False


async def test_the_switch_is_a_setting(session):
    service = InstanceSettingsService(session)
    row = await service.get_or_create()

    assert service.to_read(row).update_checks is True

    row.update_checks = False

    assert service.to_read(row).update_checks is False
