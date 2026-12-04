"""wafw00f client."""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from shared.logging import get_logger
from tools.runner import CLIToolRunner, OutputFormat, ToolNotFoundError
from tools.runner.models import CommandRecorder
from tools.runner.pacing import Pacer

logger = get_logger(__name__)

WAFW00F_BINARY = "wafw00f"
DEFAULT_TIMEOUT = 600

# wafw00f reads custom headers from a file, one `Name: Value` per line
HEADER_FLAG = "-H"


def unreadable_headers(headers: dict[str, str] | None) -> list[str]:
    """Header names wafw00f drops from the header file."""
    return sorted(name for name, value in (headers or {}).items() if ":" in value)


DEFAULT_CONCURRENCY = 6
SHARD_SIZE = 25
# measured on v2.4.2 with -a: 7 for a root that answers, 14 when every path redirects
REQUESTS_PER_URL = 14


class Wafw00fError(Exception):
    """Raised when wafw00f execution fails."""


@dataclass
class WafScan:
    """WAFs found and URLs covered by one run."""

    found: dict[str, str] = field(default_factory=dict)
    scanned: int = 0
    unfinished: int = 0


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _extract_json_array(raw: str) -> list:
    match = re.search(r"\[\s*\{.*\}\s*\]", _ANSI_RE.sub("", raw), re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def shard_size(rate: int | None) -> int:
    """Web assets per process, about one second of the rate when one is set."""
    if not rate:
        return SHARD_SIZE
    return max(1, min(SHARD_SIZE, rate // REQUESTS_PER_URL))


class Wafw00fClient:
    def __init__(
        self,
        *,
        rate: int | None = None,
        proxy_url: str | None = None,
        headers: dict[str, str] | None = None,
        concurrency: int = DEFAULT_CONCURRENCY,
        recorder: CommandRecorder | None = None,
        extra_args: list[str] | None = None,
    ) -> None:
        self.proxy_url = proxy_url
        self.headers = headers or {}
        self.unreadable_headers = unreadable_headers(self.headers)
        self.concurrency = max(1, concurrency)
        self.rate = rate
        self.recorder = recorder
        self.extra_args = extra_args or []

        try:
            self._runner = CLIToolRunner(
                WAFW00F_BINARY, default_timeout=DEFAULT_TIMEOUT
            )
        except ToolNotFoundError as e:
            raise Wafw00fError(str(e)) from e

    def detect(self, urls: list[str]) -> WafScan:
        """Fingerprint every URL across sharded wafw00f processes."""
        scan = WafScan()
        if not urls:
            return scan
        shards = _shard(urls, shard_size(self.rate))
        pacer = Pacer(self.rate)

        def paced(shard: list[str], header_path: str | None):
            pacer.wait(len(shard) * REQUESTS_PER_URL)
            return self._detect_one(shard, header_path)

        with self._header_file() as header_path:
            runs = (
                [paced(shards[0], header_path)]
                if len(shards) == 1
                else _run_all(
                    lambda shard: paced(shard, header_path),
                    shards,
                    self.concurrency,
                )
            )
        for shard, (found, complete) in zip(shards, runs, strict=True):
            if complete:
                scan.found.update(found)
                scan.scanned += len(shard)
            else:
                scan.unfinished += len(shard)
        return scan

    @contextlib.contextmanager
    def _header_file(self) -> Iterator[str | None]:
        """Write the scan's headers to a temporary file."""
        if not self.headers:
            yield None
            return
        descriptor, name = tempfile.mkstemp(prefix="wafw00f_headers_", suffix=".txt")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.writelines(
                    f"{header}: {value}\n" for header, value in self.headers.items()
                )
            yield name
        finally:
            with contextlib.suppress(OSError):
                Path(name).unlink(missing_ok=True)

    def _detect_one(
        self, urls: list[str], header_path: str | None = None
    ) -> tuple[dict[str, str], bool]:
        args = ["-f", "json", "-a", "-o", "/dev/stdout"]
        if header_path:
            args += [HEADER_FLAG, header_path]
        if self.proxy_url:
            args += ["-p", self.proxy_url]

        result = self._runner.run(
            args=args,
            input_data=urls,
            input_flag="-i",
            use_output_file=False,
            output_format=OutputFormat.PLAIN,
            silent=False,
            recorder=self.recorder,
            tool=WAFW00F_BINARY,
            extra_args=self.extra_args,
        )

        out: dict[str, str] = {}
        for rec in _extract_json_array(result.stdout):
            url = rec.get("url")
            if url and rec.get("detected") and rec.get("firewall"):
                name = rec["firewall"]
                if name and name.lower() not in ("none", "generic"):
                    out[url] = name[:100]
        return out, not result.timed_out


def _run_all(fn, shards: list[list[str]], concurrency: int) -> list[tuple[dict, bool]]:
    with ThreadPoolExecutor(max_workers=min(concurrency, len(shards))) as pool:
        return list(pool.map(fn, shards))


def _shard(urls: list[str], size: int = SHARD_SIZE) -> list[list[str]]:
    return [urls[i : i + size] for i in range(0, len(urls), size)]
