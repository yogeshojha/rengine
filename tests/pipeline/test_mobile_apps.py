from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from app.services.mobile_apps import is_new, net
from shared.definitions.mobile_apps import (
    NEW_FOR,
    Build,
    Grant,
    Platform,
    ascii_host,
    build_of,
    hosts_for,
    identifier_of,
    valid_host,
)
from shared.definitions.notifications import (
    AddedApp,
    MobileAppsAdded,
    mobile_apps_added,
)
from shared.enums.notification import NotificationSeverity, NotificationType
from shared.models.mobile_app import MobileApp, MobileAppChange, TargetMobileApps
from shared.services import mobile_apps
from shared.utils.datetime import utc_now
from tools.applinks.client import (
    AppLinksClient,
    AppLinksError,
    AppLinksUnsettledError,
)
from tools.applinks.fold import fold
from tools.applinks.models import AppLinksReport, DeclaredApp
from tools.applinks.parser import google_unsettled, parse_apple, parse_google
from tools.applinks.stores import (
    StoreClient,
    StoreError,
    StoreListing,
    app_store_url,
    listings,
    parse_app_store,
    parse_play_title,
)

pytestmark = pytest.mark.pipeline

TEAM = "A1B2C3D4E5"


class _Session:
    """The rows one target holds, behind the calls store makes."""

    def __init__(self) -> None:
        self.record: TargetMobileApps | None = None
        self.apps: list[MobileApp] = []
        self.changes: list[MobileAppChange] = []

    def execute(self, _statement) -> None:
        return None

    def scalar(self, _statement):
        return self.record

    def scalars(self, _statement):
        return list(self.apps)

    def add(self, row) -> None:
        if isinstance(row, TargetMobileApps):
            self.record = row
        elif isinstance(row, MobileAppChange):
            self.changes.append(row)
        elif row not in self.apps:
            self.apps.append(row)

    def delete(self, row) -> None:
        self.apps.remove(row)


def _android(package: str, host: str = "example.com") -> DeclaredApp:
    return DeclaredApp(
        platform=Platform.ANDROID.value,
        app_id=package,
        host=host,
        source="google",
        grants=[Grant.LINKS.value],
        fingerprints=1,
    )


def _report(
    apps: list[DeclaredApp],
    hosts: list[str],
    failed: list[str] | None = None,
    unsettled: list[str] | None = None,
) -> AppLinksReport:
    return AppLinksReport(
        hosts=hosts,
        failed=failed or [],
        apps=apps,
        unsettled={Platform.ANDROID.value: unsettled or []},
    )


def _google_error(code: str, detail: str) -> dict:
    return {"errorCode": [code], "debugString": f"* Error: unavailable: {detail}"}


@pytest.mark.parametrize(
    ("app_id", "build"),
    [
        ("com.example.app", Build.PRODUCTION),
        ("com.example.app.beta", Build.PRERELEASE),
        ("com.example.appStaging", Build.PRERELEASE),
        ("com.example.app.debug", Build.DEBUG),
        ("com.example.app-dev", Build.DEBUG),
        ("com.example.enterprise.app", Build.INTERNAL),
        ("com.example.internal.debug", Build.INTERNAL),
        ("com.example.contest", Build.PRODUCTION),
        ("com.devices.app", Build.PRODUCTION),
        ("com.betaworks.reader", Build.PRODUCTION),
        ("com.example.app.dogfood", Build.INTERNAL),
    ],
)
def test_build_reads_whole_words(app_id, build):
    assert build_of(app_id) == build.value


def test_identifier_carries_the_ios_team():
    assert identifier_of(Platform.IOS.value, "com.example.app", TEAM) == (
        f"{TEAM}.com.example.app"
    )
    assert identifier_of(Platform.ANDROID.value, "com.example.app", None) == (
        "com.example.app"
    )


def test_apple_file_in_both_formats():
    payload = {
        "applinks": {
            "apps": [],
            "details": [
                {"appID": f"{TEAM}.com.example.app", "paths": ["*"]},
                {"appIDs": [f"{TEAM}.com.example.app", f"{TEAM}.com.example.beta"]},
                {"appID": "not an app id"},
            ],
        },
        "webcredentials": {"apps": [f"{TEAM}.com.example.app"]},
        "appclips": {"apps": [f"{TEAM}.com.example.app.Clip"]},
    }
    apps = {a.app_id: a for a in parse_apple(payload, "example.com")}
    assert set(apps) == {"com.example.app", "com.example.beta", "com.example.app.Clip"}
    assert apps["com.example.app"].team_id == TEAM
    assert apps["com.example.app"].grants == [
        Grant.LINKS.value,
        Grant.CREDENTIALS.value,
    ]
    assert apps["com.example.app.Clip"].grants == [Grant.APP_CLIP.value]

    legacy = {"applinks": {"details": {f"{TEAM}.com.example.old": {"paths": ["*"]}}}}
    assert [a.app_id for a in parse_apple(legacy, "example.com")] == ["com.example.old"]


def test_google_statements_fold_per_package():
    def statement(package: str, relation: str, digest: str) -> dict:
        return {
            "relation": relation,
            "target": {
                "androidApp": {
                    "packageName": package,
                    "certificate": {"sha256Fingerprint": digest},
                }
            },
        }

    payload = {
        "statements": [
            statement(
                "com.example.app", "delegate_permission/common.handle_all_urls", "AA"
            ),
            statement(
                "com.example.app", "delegate_permission/common.get_login_creds", "BB"
            ),
            statement("com.example.app", "delegate_permission/common.unknown", "aa"),
            {"relation": "x", "target": {"web": {"site": "https://example.com"}}},
            statement("Not A Package", "x", "CC"),
        ]
    }
    (app,) = parse_google(payload, "example.com")
    assert app.app_id == "com.example.app"
    assert app.grants == [Grant.LINKS.value, Grant.CREDENTIALS.value]
    assert app.fingerprints == 2


@pytest.mark.parametrize("payload", [None, [], "x", {}, {"statements": "x"}])
def test_malformed_answers_hold_no_apps(payload):
    assert parse_apple(payload, "example.com") == []
    assert parse_google(payload, "example.com") == []


@pytest.mark.parametrize(
    ("host", "valid"),
    [
        ("example.com", True),
        ("www.example.com", True),
        ("bad host", False),
        ("example.com/path", False),
        ("localhost", False),
        ("192.0.2.10", False),
        ("xn--bcher-kva.example", True),
        ("", False),
    ],
)
def test_only_hostnames_are_sent(host, valid):
    assert valid_host(host) is valid


@pytest.mark.parametrize(
    ("payload", "unsettled"),
    [
        (_google_error("ERROR_CODE_FETCH_ERROR", "DNS name not found [0]"), True),
        (_google_error("ERROR_CODE_FETCH_ERROR", "503 Service Unavailable"), True),
        (_google_error("ERROR_CODE_FETCH_ERROR", "404 Not Found [2864]"), False),
        (_google_error("ERROR_CODE_REDIRECT", "redirects are disallowed"), False),
        ({"statements": [{}], "errorCode": ["ERROR_CODE_FETCH_ERROR"]}, False),
        ({}, False),
    ],
)
def test_google_fetch_failure_is_not_an_absent_file(payload, unsettled):
    assert google_unsettled(payload) is unsettled


class _Scripted(AppLinksClient):
    def __init__(self, google: dict[str, object]) -> None:
        self._google = google

    def apple(self, _host: str) -> list[DeclaredApp]:
        return []

    def google(self, host: str) -> list[DeclaredApp]:
        answer = self._google.get(host, [])
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_collect_separates_failed_and_unsettled_hosts():
    client = _Scripted(
        {
            "a.example.com": [_android("com.example.app", "a.example.com")],
            "b.example.com": AppLinksUnsettledError("x"),
            "c.example.com": AppLinksError("x"),
        }
    )
    hosts = ["a.example.com", "b.example.com", "c.example.com", "bad host"]
    report = client.collect(hosts, sleep=lambda _s: None)
    assert report.hosts == hosts[:3]
    assert report.failed == ["c.example.com"]
    assert report.unsettled == {Platform.ANDROID.value: ["b.example.com"]}
    assert report.settled(Platform.ANDROID.value) == {"a.example.com"}
    assert report.settled(Platform.IOS.value) == {"a.example.com", "b.example.com"}
    assert report.answered == 2


def test_collect_stops_asking_when_the_budget_ends():
    ticks = iter([0.0, 1.0, 500.0, 500.0])
    report = _Scripted({}).collect(
        ["a.example.com", "b.example.com", "c.example.com"],
        budget=120.0,
        sleep=lambda _s: None,
        clock=lambda: next(ticks),
    )
    assert report.failed == ["b.example.com", "c.example.com"]


@pytest.mark.parametrize(
    ("name", "host"),
    [
        ("Example.COM.", "example.com"),
        ("münchen.de", "xn--mnchen-3ya.de"),
        ("bbc.co.uk", "bbc.co.uk"),
        ("*.example.com", None),
        ("192.0.2.10", None),
        ("2001:db8::1", None),
        ("localhost", None),
        ("", None),
    ],
)
def test_hostnames_are_sent_in_ascii(name, host):
    assert ascii_host(name) == host


def test_only_a_registrable_domain_gets_its_www_name():
    assert hosts_for("example.com", True) == ["example.com", "www.example.com"]
    assert hosts_for("app.example.com", False) == ["app.example.com"]


def test_fold_joins_hosts_per_app_and_keeps_teams_apart():
    def ios(team: str, host: str, grant: str) -> DeclaredApp:
        return DeclaredApp(
            platform=Platform.IOS.value,
            app_id="com.example.app",
            team_id=team,
            host=host,
            source="apple",
            grants=[grant],
        )

    apps = fold(
        [
            _android("com.example.app"),
            ios("B" * 10, "example.com", Grant.LINKS.value),
            ios("A" * 10, "example.com", Grant.CREDENTIALS.value),
            ios("A" * 10, "www.example.com", Grant.LINKS.value),
        ]
    )
    assert [(a.platform, a.team_id) for a in apps] == [
        ("ios", "A" * 10),
        ("ios", "B" * 10),
        ("android", None),
    ]
    assert apps[0].hosts == {"example.com", "www.example.com"}
    assert apps[0].grants == {Grant.LINKS.value, Grant.CREDENTIALS.value}


def test_first_lookup_is_a_baseline():
    session, target = _Session(), uuid.uuid4()
    change = mobile_apps.store(
        session, target, _report([_android("com.example.app")], ["example.com"])
    )
    assert change is None
    assert [a.identifier for a in session.apps] == ["com.example.app"]
    assert session.record.first_checked_at == session.record.checked_at


def test_later_lookup_records_what_it_added_and_removed():
    session, target, scan = _Session(), uuid.uuid4(), uuid.uuid4()
    hosts = ["example.com"]
    mobile_apps.store(session, target, _report([_android("com.example.app")], hosts))
    change = mobile_apps.store(
        session,
        target,
        _report([_android("com.example.app.debug")], hosts),
        scan_id=scan,
    )
    assert change is not None
    assert change.scan_id == scan
    assert (change.apps_from, change.apps_to) == (1, 1)
    assert [a["identifier"] for a in change.added] == ["com.example.app.debug"]
    assert change.added[0]["build"] == Build.DEBUG.value
    assert [a["identifier"] for a in change.removed] == ["com.example.app"]
    assert [a.identifier for a in session.apps] == ["com.example.app.debug"]


def test_unchanged_lookup_records_nothing():
    session, target = _Session(), uuid.uuid4()
    report = _report([_android("com.example.app")], ["example.com"])
    mobile_apps.store(session, target, report)
    assert mobile_apps.store(session, target, report) is None
    assert session.changes == []


def test_a_host_that_did_not_answer_removes_nothing():
    session, target = _Session(), uuid.uuid4()
    hosts = ["example.com", "app.example.com"]
    mobile_apps.store(
        session,
        target,
        _report([_android("com.example.app", "app.example.com")], hosts),
    )
    failed = mobile_apps.store(
        session, target, _report([], hosts, failed=["app.example.com"])
    )
    assert failed is None
    assert len(session.apps) == 1
    unasked = mobile_apps.store(session, target, _report([], ["example.com"]))
    assert unasked is None
    assert len(session.apps) == 1
    unsettled = mobile_apps.store(
        session, target, _report([], hosts, unsettled=["app.example.com"])
    )
    assert unsettled is None
    assert len(session.apps) == 1
    answered = mobile_apps.store(session, target, _report([], hosts))
    assert answered is not None
    assert session.apps == []


def test_new_means_added_after_the_first_lookup():
    now = utc_now()
    first = now - timedelta(days=30)
    assert not is_new(first, first, now)
    assert is_new(now - timedelta(days=1), first, now)
    assert not is_new(now - NEW_FOR - timedelta(hours=1), first, now)


def test_notification_names_the_apps():
    apps = [AddedApp("com.example.app", Platform.ANDROID.value, Build.PRODUCTION.value)]
    payload = mobile_apps_added(
        MobileAppsAdded(target_id="t", target="example.com", total=1, apps=apps)
    )
    assert payload["type"] == NotificationType.TARGET
    assert payload["severity"] == NotificationSeverity.INFO
    assert payload["title"] == "1 new mobile app on example.com"
    assert payload["metadata"]["url"] == "/targets/t?tab=mobile-apps"

    apps.append(AddedApp("com.example.app.debug", "android", Build.DEBUG.value))
    payload = mobile_apps_added(
        MobileAppsAdded(target_id="t", target="example.com", total=2, apps=apps)
    )
    assert payload["severity"] == NotificationSeverity.WARNING
    assert "com.example.app.debug · Android · Debug" in payload["message"]


def test_app_store_answer_becomes_listings_by_bundle_id():
    payload = {
        "results": [
            {
                "bundleId": "com.example.app",
                "trackName": " Example ",
                "sellerName": "Example Ltd",
                "trackViewUrl": "https://apps.apple.com/us/app/example/id1?uo=4",
            },
            {"bundleId": "com.example.other", "trackViewUrl": "https://evil.test/x"},
            {"trackViewUrl": "https://apps.apple.com/us/app/x/id2"},
            "junk",
        ]
    }
    assert parse_app_store(payload) == {
        "com.example.app": StoreListing(
            url="https://apps.apple.com/us/app/example/id1",
            name="Example",
            seller="Example Ltd",
        )
    }
    assert parse_app_store(None) == {}


@pytest.mark.parametrize(
    "url",
    ["http://apps.apple.com/app/id1", "https://apps.apple.com.evil.test/id1", None],
)
def test_only_app_store_links_are_kept(url):
    assert app_store_url(url) is None


def test_play_title_is_the_app_name():
    page = "<html><title id='t'>Example &amp; Co - Apps on Google Play</title>"
    assert parse_play_title(page) == "Example & Co"
    assert parse_play_title("<html>") is None


class _Stores(StoreClient):
    def __init__(self, play: dict[str, object]) -> None:
        self._play = play
        self.asked: list[list[str]] = []

    def app_store(self, bundle_ids):
        self.asked.append(list(bundle_ids))
        return {"com.example.app": StoreListing(url="https://apps.apple.com/x")}

    def play(self, package: str):
        answer = self._play[package]
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_listings_keep_what_was_answered_before_a_store_stops():
    play = StoreListing(url="https://play.google.com/store/apps/details?id=a.b")
    client = _Stores({"a.b": play, "a.c": None, "a.d": StoreError("x"), "a.e": play})
    found = listings(
        client,
        [
            ("ios", "com.example.app"),
            ("ios", "com.example.app"),
            ("ios", "com.example.debug"),
            ("android", "a.b"),
            ("android", "a.c"),
            ("android", "a.d"),
            ("android", "a.e"),
        ],
        sleep=lambda _s: None,
    )
    assert client.asked == [["com.example.app", "com.example.debug"]]
    assert found[("ios", "com.example.app")].url == "https://apps.apple.com/x"
    assert found[("ios", "com.example.debug")] is None
    assert found[("android", "a.b")] == play
    assert found[("android", "a.c")] is None
    assert ("android", "a.d") not in found
    assert ("android", "a.e") not in found


def test_apps_on_a_host_asked_for_the_first_time_are_not_news():
    session, target = _Session(), uuid.uuid4()
    mobile_apps.store(
        session, target, _report([_android("com.example.app")], ["example.com"])
    )
    hosts = ["example.com", "app.example.com"]
    wider = mobile_apps.store(
        session,
        target,
        _report(
            [
                _android("com.example.app"),
                _android("com.example.second", "app.example.com"),
            ],
            hosts,
        ),
    )
    assert wider is None
    second = next(a for a in session.apps if a.app_id == "com.example.second")
    assert second.first_seen == session.record.first_checked_at
    later = mobile_apps.store(
        session,
        target,
        _report(
            [
                _android("com.example.app"),
                _android("com.example.second", "app.example.com"),
                _android("com.example.third", "app.example.com"),
            ],
            hosts,
        ),
    )
    assert [a["app_id"] for a in later.added] == ["com.example.third"]
    assert (later.apps_from, later.apps_to) == (2, 3)


def test_changes_between_two_runs_are_netted():
    def app(identifier):
        return {"platform": "android", "identifier": identifier}

    changes = [
        MobileAppChange(target_id=uuid.uuid4(), added=[app("a"), app("b")]),
        MobileAppChange(
            target_id=uuid.uuid4(), added=[app("c")], removed=[app("a"), app("z")]
        ),
        MobileAppChange(target_id=uuid.uuid4(), added=[app("z")]),
    ]
    between = net(changes)
    assert (between.added, between.removed) == (2, 0)
