"""Apple app site association files and Digital Asset Links statements, as declared apps."""

from __future__ import annotations

from shared.definitions.mobile_apps import (
    ANDROID_PACKAGE,
    ANDROID_RELATIONS,
    APPLE_APP_ID,
    APPLE_SERVICES,
    GOOGLE_FETCH_ERROR,
    GOOGLE_FILE_ABSENT,
    MAX_APP_ID_LENGTH,
    MAX_APPS,
    Platform,
    Source,
)
from tools.applinks.fold import ordered_grants
from tools.applinks.models import DeclaredApp


def _apple_ids(section: object) -> list[str]:
    """Every app ID one service section names, in either file format."""
    if not isinstance(section, dict):
        return []
    found: list[object] = []
    apps = section.get("apps")
    if isinstance(apps, list):
        found += apps
    details = section.get("details")
    if isinstance(details, dict):
        found += list(details)
    elif isinstance(details, list):
        for entry in details:
            if not isinstance(entry, dict):
                continue
            found.append(entry.get("appID"))
            ids = entry.get("appIDs")
            if isinstance(ids, list):
                found += ids
    return [value for value in found if isinstance(value, str)]


def parse_apple(payload: object, host: str) -> list[DeclaredApp]:
    if not isinstance(payload, dict):
        return []
    grants: dict[tuple[str, str], set[str]] = {}
    for service, grant in APPLE_SERVICES.items():
        for value in _apple_ids(payload.get(service)):
            match = APPLE_APP_ID.match(value.strip())
            if match is None or len(match.group(2)) > MAX_APP_ID_LENGTH:
                continue
            grants.setdefault((match.group(1), match.group(2)), set()).add(grant)
    return [
        DeclaredApp(
            platform=Platform.IOS.value,
            app_id=app_id,
            team_id=team_id,
            host=host,
            source=Source.APPLE.value,
            grants=ordered_grants(found),
        )
        for (team_id, app_id), found in sorted(grants.items())[:MAX_APPS]
    ]


def google_unsettled(payload: object) -> bool:
    """Whether Google could not fetch the host's file, other than finding none."""
    if not isinstance(payload, dict) or payload.get("statements"):
        return False
    codes = payload.get("errorCode")
    if not isinstance(codes, list) or GOOGLE_FETCH_ERROR not in codes:
        return False
    return GOOGLE_FILE_ABSENT not in str(payload.get("debugString") or "")


def parse_google(payload: object, host: str) -> list[DeclaredApp]:
    if not isinstance(payload, dict):
        return []
    statements = payload.get("statements")
    if not isinstance(statements, list):
        return []
    grants: dict[str, set[str]] = {}
    fingerprints: dict[str, set[str]] = {}
    for statement in statements:
        if not isinstance(statement, dict):
            continue
        target = statement.get("target")
        app = target.get("androidApp") if isinstance(target, dict) else None
        if not isinstance(app, dict):
            continue
        package = app.get("packageName")
        if (
            not isinstance(package, str)
            or len(package) > MAX_APP_ID_LENGTH
            or ANDROID_PACKAGE.match(package) is None
        ):
            continue
        found = grants.setdefault(package, set())
        grant = ANDROID_RELATIONS.get(str(statement.get("relation")))
        if grant:
            found.add(grant)
        certificate = app.get("certificate")
        digest = (
            certificate.get("sha256Fingerprint")
            if isinstance(certificate, dict)
            else None
        )
        if isinstance(digest, str) and digest:
            fingerprints.setdefault(package, set()).add(digest.upper())
    return [
        DeclaredApp(
            platform=Platform.ANDROID.value,
            app_id=package,
            host=host,
            source=Source.GOOGLE.value,
            grants=ordered_grants(found),
            fingerprints=len(fingerprints.get(package, ())),
        )
        for package, found in sorted(grants.items())[:MAX_APPS]
    ]
