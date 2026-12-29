from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence

import httpx

from shared.definitions.mobile_apps import (
    APPLE_URL,
    GOOGLE_URL,
    LOOKUP_BUDGET,
    MAX_RESPONSE_BYTES,
    REQUEST_SPACING,
    REQUEST_TIMEOUT,
    Platform,
    valid_host,
)
from shared.http import get_sync_client
from tools.applinks.models import AppLinksReport, DeclaredApp
from tools.applinks.parser import google_unsettled, parse_apple, parse_google

_RATE_LIMITED = 429
# a host the source holds no file for
_ABSENT = frozenset({httpx.codes.BAD_REQUEST, httpx.codes.NOT_FOUND})


class AppLinksError(Exception):
    """A source did not answer or returned something unreadable."""


class AppLinksRateLimitedError(AppLinksError):
    """A source refused the request at its rate limit."""


class AppLinksUnsettledError(AppLinksError):
    """A source answered without saying what the host declares."""


def _read_capped(resp: httpx.Response) -> bytes | None:
    """The body, or None past MAX_RESPONSE_BYTES."""
    body = bytearray()
    for chunk in resp.iter_bytes():
        body += chunk
        if len(body) > MAX_RESPONSE_BYTES:
            return None
    return bytes(body)


class AppLinksClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or get_sync_client(
            timeout=httpx.Timeout(REQUEST_TIMEOUT), follow_redirects=False
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> AppLinksClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _get(self, name: str, url: str, params: dict | None = None) -> object | None:
        """The decoded answer, or None when the source holds nothing for the host."""
        try:
            with self._client.stream("GET", url, params=params) as resp:
                status = resp.status_code
                body = _read_capped(resp) if status == httpx.codes.OK else b""
        except httpx.TimeoutException:
            msg = f"{name} did not answer within {REQUEST_TIMEOUT:.0f} seconds."
            raise AppLinksError(msg) from None
        except httpx.HTTPError as exc:
            msg = f"{name} could not be reached: {type(exc).__name__}."
            raise AppLinksError(msg) from None
        if status == _RATE_LIMITED:
            msg = f"{name} rate limit reached."
            raise AppLinksRateLimitedError(msg)
        if status in _ABSENT:
            return None
        if status != httpx.codes.OK:
            msg = f"{name} returned HTTP {status}."
            raise AppLinksError(msg)
        if body is None:
            msg = f"{name} returned an oversized answer."
            raise AppLinksError(msg)
        try:
            return json.loads(body)
        except ValueError:
            msg = f"{name} returned an unreadable answer."
            raise AppLinksUnsettledError(msg) from None

    def apple(self, host: str) -> list[DeclaredApp]:
        return parse_apple(self._get("Apple", APPLE_URL.format(host=host)), host)

    def google(self, host: str) -> list[DeclaredApp]:
        payload = self._get(
            "Google", GOOGLE_URL, {"source.web.site": f"https://{host}"}
        )
        if google_unsettled(payload):
            msg = f"Google could not fetch the file of {host}."
            raise AppLinksUnsettledError(msg)
        return parse_google(payload, host)

    def collect(
        self,
        hosts: Sequence[str],
        *,
        spacing: float = REQUEST_SPACING,
        budget: float = LOOKUP_BUDGET,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> AppLinksReport:
        """Ask both sources about each host, until a rate limit or the budget ends."""
        report = AppLinksReport(hosts=[h for h in hosts if valid_host(h)])
        deadline = clock() + budget
        lookups = (
            (Platform.IOS.value, self.apple),
            (Platform.ANDROID.value, self.google),
        )
        for index, host in enumerate(report.hosts):
            if report.rate_limited or clock() >= deadline:
                report.failed.append(host)
                continue
            if index and spacing:
                sleep(spacing)
            failed = False
            for platform, lookup in lookups:
                try:
                    report.apps += lookup(host)
                except AppLinksRateLimitedError:
                    report.rate_limited = True
                    failed = True
                    break
                except AppLinksUnsettledError:
                    report.unsettled.setdefault(platform, []).append(host)
                except AppLinksError:
                    failed = True
            if failed:
                report.failed.append(host)
        return report
