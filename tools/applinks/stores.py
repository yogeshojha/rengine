"""Store listings for app IDs, from the App Store lookup and Google Play."""

from __future__ import annotations

import html
import json
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from shared.definitions.mobile_apps import (
    APP_STORE_BATCH,
    APP_STORE_HOST,
    APP_STORE_LOOKUP_URL,
    MAX_NAME_LENGTH,
    MAX_RESPONSE_BYTES,
    MAX_STORE_URL_LENGTH,
    PLAY_STORE_URL,
    PLAY_TITLE_SUFFIX,
    REQUEST_SPACING,
    REQUEST_TIMEOUT,
    STORE_BUDGET,
    Platform,
)
from shared.http import get_sync_client
from shared.logging import get_logger

logger = get_logger(__name__)

_TITLE = re.compile(r"<title[^>]*>([^<]*)", re.IGNORECASE)
_TITLE_END = b"</title>"


class StoreError(Exception):
    """A store did not answer or refused the request."""


@dataclass(frozen=True)
class StoreListing:
    url: str
    name: str | None = None
    seller: str | None = None


def _text(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:MAX_NAME_LENGTH]


def app_store_url(value: object) -> str | None:
    """The listing URL without its tracking query, or None off the App Store."""
    if not isinstance(value, str):
        return None
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.hostname != APP_STORE_HOST:
        return None
    url = f"https://{APP_STORE_HOST}{parts.path}"
    return url if len(url) <= MAX_STORE_URL_LENGTH else None


def parse_app_store(payload: object) -> dict[str, StoreListing]:
    """Listings by bundle ID."""
    results = payload.get("results") if isinstance(payload, dict) else None
    found: dict[str, StoreListing] = {}
    for entry in results if isinstance(results, list) else []:
        if not isinstance(entry, dict):
            continue
        bundle_id = entry.get("bundleId")
        url = app_store_url(entry.get("trackViewUrl"))
        if isinstance(bundle_id, str) and url:
            found[bundle_id] = StoreListing(
                url=url,
                name=_text(entry.get("trackName")),
                seller=_text(entry.get("sellerName")),
            )
    return found


def parse_play_title(page: str) -> str | None:
    match = _TITLE.search(page)
    if match is None:
        return None
    return _text(html.unescape(match.group(1)).removesuffix(PLAY_TITLE_SUFFIX))


class StoreClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or get_sync_client(
            timeout=httpx.Timeout(REQUEST_TIMEOUT), follow_redirects=False
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> StoreClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _read(
        self, name: str, url: str, params: dict, until: bytes | None = None
    ) -> tuple[int, bytes]:
        """The status and body, read to `until` or MAX_RESPONSE_BYTES."""
        try:
            with self._client.stream("GET", url, params=params) as resp:
                body = bytearray()
                if resp.status_code == httpx.codes.OK:
                    for chunk in resp.iter_bytes():
                        body += chunk
                        if len(body) >= MAX_RESPONSE_BYTES or (until and until in body):
                            break
                return resp.status_code, bytes(body[:MAX_RESPONSE_BYTES])
        except httpx.HTTPError as exc:
            msg = f"{name} could not be reached: {type(exc).__name__}."
            raise StoreError(msg) from None

    def app_store(self, bundle_ids: Sequence[str]) -> dict[str, StoreListing]:
        """Listings for up to APP_STORE_BATCH bundle IDs in one request."""
        ids = list(dict.fromkeys(bundle_ids))[:APP_STORE_BATCH]
        if not ids:
            return {}
        status, body = self._read(
            "App Store",
            APP_STORE_LOOKUP_URL,
            {"bundleId": ",".join(ids)},
        )
        if status != httpx.codes.OK:
            msg = f"App Store returned HTTP {status}."
            raise StoreError(msg)
        try:
            return parse_app_store(json.loads(body))
        except ValueError:
            msg = "App Store returned an unreadable answer."
            raise StoreError(msg) from None

    def play(self, package: str) -> StoreListing | None:
        """The listing, or None when Google Play has none."""
        url = PLAY_STORE_URL.format(app_id=package)
        status, body = self._read(
            "Google Play",
            PLAY_STORE_URL.partition("?")[0],
            {"id": package, "hl": "en"},
            until=_TITLE_END,
        )
        if status == httpx.codes.NOT_FOUND:
            return None
        if status != httpx.codes.OK:
            msg = f"Google Play returned HTTP {status}."
            raise StoreError(msg)
        return StoreListing(
            url=url, name=parse_play_title(body.decode("utf-8", "replace"))
        )


def listings(
    client: StoreClient,
    apps: Sequence[tuple[str, str]],
    *,
    budget: float = STORE_BUDGET,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[tuple[str, str], StoreListing | None]:
    """The listing of each platform and app ID asked before the budget ended."""
    wanted = list(dict.fromkeys(apps))
    ios = [app_id for platform, app_id in wanted if platform == Platform.IOS.value]
    android = [a for platform, a in wanted if platform == Platform.ANDROID.value]
    deadline = clock() + budget
    found: dict[tuple[str, str], StoreListing | None] = {}
    try:
        for start in range(0, len(ios), APP_STORE_BATCH):
            if clock() >= deadline:
                return found
            batch = ios[start : start + APP_STORE_BATCH]
            listed = client.app_store(batch)
            for app_id in batch:
                found[(Platform.IOS.value, app_id)] = listed.get(app_id)
            sleep(REQUEST_SPACING)
        for package in android:
            if clock() >= deadline:
                return found
            found[(Platform.ANDROID.value, package)] = client.play(package)
            sleep(REQUEST_SPACING)
    except StoreError as exc:
        logger.warning("store lookups stopped", error=str(exc))
    return found
