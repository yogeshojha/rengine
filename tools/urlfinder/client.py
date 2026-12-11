from __future__ import annotations

import re
from dataclasses import dataclass

from tools.runner import CLIToolRunner, OutputFormat, ToolNotFoundError
from tools.runner.models import CommandRecorder

URLFINDER_BINARY = "urlfinder"
DEFAULT_TIMEOUT = 900
# seconds for one request to an archive
REQUEST_SECONDS = 180
URLFINDER_ALIASES: dict[str, str] = {"-d": "-list", "-j": "-jsonl", "-o": "-output"}
_SOURCE_ROW = re.compile(r"^\s*(\w+)\s+\S+\s+(\d+)\s+(\d+)\s*$")


class UrlfinderError(Exception):
    pass


@dataclass(frozen=True)
class Collected:
    urls: list[str]
    failed: list[str]


def failed_sources(stderr: str) -> list[str]:
    """Sources the -stats table shows with an error and no result."""
    failed = []
    for line in stderr.splitlines():
        row = _SOURCE_ROW.match(line)
        if row and int(row.group(3)) and not int(row.group(2)):
            failed.append(row.group(1))
    return failed


class UrlfinderClient:
    """Passive URL discovery from public archives."""

    def __init__(
        self,
        *,
        timeout: int = REQUEST_SECONDS,
        proxy_url: str | None = None,
        recorder: CommandRecorder | None = None,
        extra_args: list[str] | None = None,
    ) -> None:
        self.timeout = timeout
        self.proxy_url = proxy_url
        self.recorder = recorder
        self.extra_args = extra_args or []

        try:
            self._runner = CLIToolRunner(
                URLFINDER_BINARY,
                default_timeout=DEFAULT_TIMEOUT,
                aliases=URLFINDER_ALIASES,
            )
        except ToolNotFoundError as e:
            raise UrlfinderError(str(e)) from e

    def collect(self, domain: str) -> Collected:
        args = [
            "-d",
            domain,
            "-all",
            "-no-color",
            "-stats",
            "-timeout",
            str(self.timeout),
        ]
        if self.proxy_url:
            args += ["-proxy", self.proxy_url]
        result = self._runner.run(
            args=args,
            use_output_file=False,
            output_format=OutputFormat.PLAIN,
            json_flag="-jsonl",
            silent=False,
            silent_flag="-silent",
            recorder=self.recorder,
            tool=URLFINDER_BINARY,
            extra_args=self.extra_args,
        )
        return Collected(
            urls=[line.strip() for line in result.output_lines if line.strip()],
            failed=failed_sources(result.stderr),
        )
