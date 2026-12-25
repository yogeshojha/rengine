"""Mobile apps a target's hosts declare in Apple and Android association files."""

from __future__ import annotations

import re
from datetime import timedelta
from enum import StrEnum

APPLE_URL = "https://app-site-association.cdn-apple.com/a/v1/{host}"
GOOGLE_URL = "https://digitalassetlinks.googleapis.com/v1/statements:list"
PLAY_STORE_URL = "https://play.google.com/store/apps/details?id={app_id}"
APP_STORE_LOOKUP_URL = "https://itunes.apple.com/lookup"
APP_STORE_HOST = "apps.apple.com"
PLAY_TITLE_SUFFIX = " - Apps on Google Play"

STALE_AFTER = timedelta(days=7)
NEW_FOR = timedelta(days=7)
REQUEST_TIMEOUT = 10.0
REQUEST_SPACING = 0.2
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
LOOKUP_BATCH = 5
LOOKUP_BUDGET = 120.0
STORE_BUDGET = 90.0
TOOL_STORE_BUDGET = 10.0
STORE_RECHECK = timedelta(days=30)
APP_STORE_BATCH = 50

MAX_HOSTS = 30
MAX_HOST_NAMES_READ = 5000
MAX_APPS = 500
MAX_HOSTS_PER_APP = 20
MAX_CHANGE_APPS = 100
MAX_CHANGES_SHOWN = 10
SAMPLE_APPS = 5

MAX_HOST_LENGTH = 253
MAX_APP_ID_LENGTH = 255
MAX_IDENTIFIER_LENGTH = 300
MAX_TEAM_LENGTH = 32
MAX_ERROR_LENGTH = 1000
MAX_NAME_LENGTH = 255
MAX_STORE_URL_LENGTH = 500

HOST_PATTERN = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$"
)
APPLE_APP_ID = re.compile(r"^([A-Z0-9]{10})\.([A-Za-z0-9][A-Za-z0-9._-]*)$")
ANDROID_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$")
_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")


class Platform(StrEnum):
    IOS = "ios"
    ANDROID = "android"


PLATFORM_ORDER: tuple[str, ...] = tuple(p.value for p in Platform)

PLATFORM_LABELS: dict[str, str] = {
    Platform.IOS.value: "iOS",
    Platform.ANDROID.value: "Android",
}


class Build(StrEnum):
    PRODUCTION = "production"
    PRERELEASE = "prerelease"
    DEBUG = "debug"
    INTERNAL = "internal"


BUILD_LABELS: dict[str, str] = {
    Build.PRODUCTION.value: "Production",
    Build.PRERELEASE.value: "Pre-release",
    Build.DEBUG.value: "Debug",
    Build.INTERNAL.value: "Internal",
}

# strongest first
BUILD_WORDS: tuple[tuple[str, frozenset[str]], ...] = (
    (
        Build.INTERNAL.value,
        frozenset(
            {"internal", "enterprise", "inhouse", "dogfood", "fishfood", "teamfood"}
        ),
    ),
    (Build.DEBUG.value, frozenset({"debug", "dev", "development", "local"})),
    (
        Build.PRERELEASE.value,
        frozenset(
            {
                "alpha",
                "beta",
                "canary",
                "nightly",
                "preview",
                "qa",
                "stage",
                "staging",
                "stg",
                "test",
            }
        ),
    ),
)


class Grant(StrEnum):
    LINKS = "links"
    CREDENTIALS = "credentials"
    APP_CLIP = "app_clip"
    HANDOFF = "handoff"
    ORIGIN = "origin"


GRANT_ORDER: tuple[str, ...] = tuple(g.value for g in Grant)

GRANT_LABELS: dict[str, str] = {
    Grant.LINKS.value: "App links",
    Grant.CREDENTIALS.value: "Shared credentials",
    Grant.APP_CLIP.value: "App Clip",
    Grant.HANDOFF.value: "Handoff",
    Grant.ORIGIN.value: "Trusted Web Activity",
}

APPLE_SERVICES: dict[str, str] = {
    "applinks": Grant.LINKS.value,
    "webcredentials": Grant.CREDENTIALS.value,
    "appclips": Grant.APP_CLIP.value,
    "activitycontinuation": Grant.HANDOFF.value,
}

ANDROID_RELATIONS: dict[str, str] = {
    "delegate_permission/common.handle_all_urls": Grant.LINKS.value,
    "delegate_permission/common.get_login_creds": Grant.CREDENTIALS.value,
    "delegate_permission/common.use_as_origin": Grant.ORIGIN.value,
}


class Source(StrEnum):
    APPLE = "apple"
    GOOGLE = "google"


SOURCE_ORDER: tuple[str, ...] = tuple(s.value for s in Source)

SOURCE_LABELS: dict[str, str] = {
    Source.APPLE.value: "Apple association cache",
    Source.GOOGLE.value: "Google Digital Asset Links",
}

SOURCE_PLATFORM: dict[str, str] = {
    Source.APPLE.value: Platform.IOS.value,
    Source.GOOGLE.value: Platform.ANDROID.value,
}

NOT_APPLICABLE_REASON = "Applies to domain and URL targets."
LOOKUPS_OFF_REASON = "Mobile app lookups are off in Settings."
NO_ANSWER = "No answer from Apple or Google."
RATE_LIMITED = "Apple or Google rate limit reached."


GOOGLE_FETCH_ERROR = "ERROR_CODE_FETCH_ERROR"
GOOGLE_FILE_ABSENT = "404 Not Found"


def valid_host(host: str) -> bool:
    return len(host) <= MAX_HOST_LENGTH and HOST_PATTERN.match(host) is not None


def ascii_host(name: str) -> str | None:
    """The lowercase ASCII form of a hostname, or None when it is not one."""
    try:
        host = name.strip().rstrip(".").lower().encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return host if valid_host(host) else None


def hosts_for(host: str, apex: bool) -> list[str]:
    """A host and, for a registrable domain, its www name."""
    return [host, f"www.{host}"] if apex else [host]


def build_of(app_id: str) -> str:
    """The build an app ID names, read from its words."""
    words = {word.lower() for word in _WORDS.findall(app_id)}
    for build, markers in BUILD_WORDS:
        if words & markers:
            return build
    return Build.PRODUCTION.value


def identifier_of(platform: str, app_id: str, team_id: str | None) -> str:
    if platform == Platform.IOS.value and team_id:
        return f"{team_id}.{app_id}"
    return app_id
