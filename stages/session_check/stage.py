from __future__ import annotations

import hashlib

import httpx

from shared.enums.scan import Phase, StageGroup, StageRole
from shared.enums.target import TargetType
from shared.logging import get_logger
from shared.utils.validation import validate_target
from stages.base import ALL_TARGETS, Stage, StageResult
from stages.session_check.config import SessionCheckConfig

REQUEST_TIMEOUT = 15

logger = get_logger(__name__)

_UNAUTHORISED = (401, 403)
_SERVER_ERROR = 500
_BODY_SAMPLE = 64 * 1024
_BODY_CAP = 8 * 1024 * 1024


class Verdict:
    LIVE = "live"
    IGNORED = "ignored"
    REFUSED = "refused"
    UNANSWERED = "unanswered"


class SessionCheckStage(Stage):
    name = "session_check"
    title = "Session check"
    description = "Check the scan context's credentials before the scan runs."
    phase = Phase.DISCOVERY.value
    depends_on = frozenset({"seed_resolution"})
    group = StageGroup.WEB.value
    role = StageRole.SUPPORT.value
    consumes = frozenset()
    produces = frozenset()
    applies_to = ALL_TARGETS
    touches_target = True
    deferrable = False
    config_model = SessionCheckConfig

    def should_run(self) -> bool:
        return bool(self.cfg.enabled and self.ctx.resolved.auth_headers())

    def run(self) -> StageResult:
        self._check_abort()
        candidates = self._candidates()
        if not candidates:
            return self._result(
                Verdict.UNANSWERED,
                "The target has no URL to request. The session was not checked.",
            )

        client = self._client()
        try:
            for url in candidates:
                self._check_abort()
                outcome = self._compare(client, url)
                if outcome is not None:
                    verdict, detail = outcome
                    return self._result(verdict, detail, url=url)
        finally:
            client.close()

        return self._result(
            Verdict.UNANSWERED,
            f"No answer from {' or '.join(candidates)}. The session was not checked.",
        )

    def _candidates(self) -> list[str]:
        value = self.ctx.target_value.strip().rstrip("/")
        if not value:
            return []
        scheme = self.net_options().probe_scheme
        if self.ctx.target_type == TargetType.URL.value:
            if validate_target(value) is None:
                return []
            return [value] if scheme is None or value.startswith(f"{scheme}://") else []
        if self.ctx.target_type != TargetType.DOMAIN.value:
            return []
        schemes = [scheme] if scheme else ["https", "http"]
        return [f"{s}://{value}" for s in schemes]

    def _client(self) -> httpx.Client:
        return httpx.Client(
            timeout=REQUEST_TIMEOUT,
            follow_redirects=self.follow_redirects(True),
            verify=False,  # noqa: S501
            proxy=self.ctx.resolved.proxy_url or None,
        )

    def _compare(self, client: httpx.Client, url: str) -> tuple[str, str] | None:
        resolved = self.ctx.resolved
        signed = self._get(client, url, resolved.headers)
        if signed is None:
            return None
        bare = self._get(client, url, resolved.headers_without_auth())
        if bare is None:
            return None

        if signed.status in _UNAUTHORISED:
            return (
                Verdict.REFUSED,
                f"{url} refused the scan context's credentials with {signed.status}.",
            )
        if signed.status == bare.status and signed.digest == bare.digest:
            return (
                Verdict.IGNORED,
                f"{url} answered {signed.status} and the same {signed.length:,} bytes "
                "with and without the credentials. Requests in this scan are not "
                "authenticated.",
            )
        changed = (
            f"status {bare.status} to {signed.status}"
            if signed.status != bare.status
            else f"a different body, {bare.length:,} to {signed.length:,} bytes"
        )
        return (
            Verdict.LIVE,
            f"{url} answers differently with the credentials: {changed}",
        )

    def _get(self, client: httpx.Client, url: str, headers: dict) -> _Answer | None:
        sample = bytearray()
        length = 0
        try:
            with client.stream("GET", url, headers=headers or None) as response:
                status = response.status_code
                if status >= _SERVER_ERROR:
                    return None
                for chunk in response.iter_bytes():
                    if len(sample) < _BODY_SAMPLE:
                        sample += chunk[: _BODY_SAMPLE - len(sample)]
                    length += len(chunk)
                    if length >= _BODY_CAP:
                        break
        except (httpx.HTTPError, ValueError) as e:
            logger.info("session check could not reach %s: %s", url, e)
            return None
        return _Answer(
            status=status,
            digest=hashlib.sha256(bytes(sample)).hexdigest(),
            length=length,
        )

    def _result(self, verdict: str, detail: str, url: str | None = None) -> StageResult:
        counts = {"checked": 1 if url else 0}
        self.emit_progress(detail)
        if verdict == Verdict.LIVE:
            return StageResult(counts=counts)
        return StageResult(counts=counts, warnings=[detail], partial=True)


class _Answer:
    __slots__ = ("digest", "length", "status")

    def __init__(self, status: int, digest: str, length: int) -> None:
        self.status = status
        self.digest = digest
        self.length = length
