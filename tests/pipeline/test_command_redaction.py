from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from shared.services.orchestrator.tracking import ScanCommandRecorder
from shared.services.scan_resolve import (
    MASK,
    ResolvedScanConfig,
    holding_secrets,
    redact_command,
    redact_credentials,
    redact_recorded,
    run_secrets,
    scrub_error,
)
from tools.dalfox.client import DalfoxClient, DalfoxOptions
from tools.nuclei.client import NucleiClient, NucleiOptions

pytestmark = pytest.mark.pipeline

_TOKEN = "eyJhbGciOiJIUzI1NiJ9.payload"


@pytest.mark.parametrize(
    "command",
    [
        f"httpx -l /tmp/t.txt -header Authorization: Bearer {_TOKEN} -silent",
        f"katana -list /tmp/t -header Authorization: Bearer {_TOKEN} -jsonl",
        f"nuclei -list /tmp/t -header Authorization: Bearer {_TOKEN} -jsonl",
        f"ffuf -w /tmp/w.txt:FUZZ -H Authorization: Bearer {_TOKEN} -mc 200",
        f'httpx -header "Authorization: Bearer {_TOKEN}" -silent',
        f"katana -headers Authorization: Bearer {_TOKEN} -jsonl",
    ],
)
def test_every_header_flag_the_tools_take_is_redacted(command: str):
    redacted = redact_command(command)
    assert _TOKEN not in redacted
    assert MASK in redacted


def test_a_header_name_outside_the_sensitive_list_is_redacted():
    redacted = redact_command("httpx -header X-Company-Session: s3cr3tvalue -silent")
    assert "s3cr3tvalue" not in redacted
    assert "X-Company-Session" in redacted


def test_the_flags_around_a_header_survive():
    redacted = redact_command(
        f"httpx -l /tmp/t.txt -header Cookie: sid={_TOKEN} -threads 150 -silent"
    )
    assert redacted.endswith("-threads 150 -silent")
    assert redacted.startswith("httpx -l /tmp/t.txt -header Cookie: ")


@pytest.mark.parametrize(
    "command",
    [
        "naabu -timeout 3s -top-ports 100",
        "ffuf -w /tmp/w.txt:FUZZ -u https://a/FUZZ -maxtime 60",
        "httpx -l /tmp/t.txt -threads 150 -silent",
    ],
)
def test_an_ordinary_flag_is_left_alone(command: str):
    assert redact_command(command) == command


def test_a_run_secret_is_masked_wherever_it_lands():
    recorded = redact_recorded(
        f"httpx -u https://a/?t={_TOKEN} -silent", secrets=[_TOKEN]
    )
    assert _TOKEN not in recorded
    assert MASK in recorded


def test_redact_recorded_handles_no_text_and_no_secrets():
    assert redact_recorded(None) == ""
    assert redact_recorded("naabu -top-ports 100") == "naabu -top-ports 100"


_QUOTED = "QUOTEDCANARY5e21b7"
_QUOTED_HEADERS = {
    "Cookie": f'sid="{_QUOTED}"',
    "Authorization": f'Digest username="x", response="{_QUOTED}"',
}


@pytest.mark.parametrize("name", list(_QUOTED_HEADERS))
def test_a_quoted_header_value_is_masked_whole(name: str):
    value = _QUOTED_HEADERS[name]
    command = f"httpx -l /tmp/t.txt -header {name}: {value} -threads 150 -silent"
    assert _QUOTED not in redact_command(command)
    recorded = redact_recorded(command, secrets=[value])
    assert _QUOTED not in recorded
    assert recorded.endswith(f"-header {name}: {MASK} -threads 150 -silent")


@pytest.mark.parametrize("name", list(_QUOTED_HEADERS))
def test_a_failure_keeps_no_quoted_header_value(name: str):
    value = _QUOTED_HEADERS[name]
    scrubbed = scrub_error(f"nuclei -header {name}: {value} exited 1", [value])
    assert _QUOTED not in scrubbed


@pytest.mark.parametrize(
    "line",
    [
        f"curl -X 'GET' -H 'Cookie: sid=\"{_QUOTED}\"' 'https://x/'",
        f"curl -X 'GET' -H 'Authorization: Digest username=\"x\", "
        f"response=\"{_QUOTED}\"' 'https://x/'",
    ],
)
def test_a_curl_line_keeps_no_quoted_credential(line: str):
    shown = redact_credentials(line)
    assert _QUOTED not in shown
    assert shown.endswith("'https://x/'")


_JSON_HEADER = {"X-Data": f'{{"k" : "{_QUOTED}"}}'}


def _bound() -> ResolvedScanConfig:
    return ResolvedScanConfig(
        target_value="example.com", target_type="domain", headers=_JSON_HEADER
    )


def test_the_nuclei_coverage_command_keeps_no_header_tail():
    client = NucleiClient.__new__(NucleiClient)
    client.options = NucleiOptions(headers=dict(_JSON_HEADER))
    with holding_secrets(_bound()):
        command = client._command(["https://example.com"])
    assert _QUOTED not in command
    assert f"-header X-Data: {MASK}" in command


def test_the_dalfox_coverage_command_keeps_no_header_tail():
    raw = f"dalfox pipe --headers X-Data: {_JSON_HEADER['X-Data']} --format jsonl"
    client = DalfoxClient.__new__(DalfoxClient)
    client.options = DalfoxOptions(headers=dict(_JSON_HEADER))
    client.extra_args = []
    client._runner = SimpleNamespace(
        run=lambda **_: SimpleNamespace(
            command=raw, exit_code=0, error=None, json_records=[]
        )
    )
    with holding_secrets(_bound()):
        run = client.scan(["https://example.com/?q=1"])
    assert _QUOTED not in run.command
    assert run.command.endswith("--format jsonl")


class _Session:
    def __init__(self, rows: list) -> None:
        self.rows = rows

    def __enter__(self) -> _Session:
        return self

    def __exit__(self, *exc) -> bool:
        return False

    def add(self, row) -> None:
        self.rows.append(row)

    def commit(self) -> None:
        pass

    def refresh(self, row) -> None:
        pass


class _Events:
    def __init__(self) -> None:
        self.started: list[str] = []

    def command_started(self, **fields) -> None:
        self.started.append(fields["command"])


@pytest.mark.parametrize("name", list(_QUOTED_HEADERS))
def test_the_recorded_command_and_its_event_keep_no_quoted_header(name: str):
    value = _QUOTED_HEADERS[name]
    rows: list = []
    events = _Events()
    config = ResolvedScanConfig(
        target_value="example.com", target_type="domain", headers={name: value}
    )
    recorder = ScanCommandRecorder(
        session_factory=lambda: _Session(rows),
        scan_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        events=events,
        secrets=run_secrets(config),
    )
    recorder.start("httpx", f"httpx -header {name}: {value} -silent")
    assert _QUOTED not in rows[0].command
    assert _QUOTED not in events.started[0]
