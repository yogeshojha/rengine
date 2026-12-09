from __future__ import annotations

from types import SimpleNamespace

import pytest

from shared.definitions.vulnerabilities import CoverageStatus
from stages.url_discovery.providers import ProviderContext, archive
from stages.url_discovery.providers.archive import ArchiveProvider
from stages.url_discovery.providers.base import ProviderResult
from tools.urlfinder import client as urlfinder
from tools.urlfinder.client import Collected, failed_sources

pytestmark = pytest.mark.pipeline

# urlfinder v0.0.3 -stats on stderr, vulnweb.com at -timeout 10, 2026-12-09
STATS = """[INF] Found 0 urls for vulnweb.com in 10 seconds 1 millisecond
[INF] Printing source statistics for vulnweb.com
 Source               Duration      Results     Errors
────────────────────────────────────────────────────────
 alienvault           104ms               0          0
 commoncrawl          7.462s              0          1
 urlscan              0s                  0          0
 virustotal           0s                  0          0
 waybackarchive       10.001s             0          1
"""


def test_a_source_with_an_error_and_no_result_failed():
    assert failed_sources(STATS) == ["commoncrawl", "waybackarchive"]


def test_a_source_that_returned_urls_did_not_fail():
    assert (
        failed_sources(" waybackarchive       29.1s           12404          1\n") == []
    )


class _Runner:
    def __init__(self, _binary, **kwargs):
        self.kwargs = kwargs

    def run(self, **kwargs):
        self.ran = kwargs
        return SimpleNamespace(output_lines=["https://a.example.com/x"], stderr=STATS)


def test_the_client_asks_for_source_statistics_at_the_archive_timeout(monkeypatch):
    monkeypatch.setattr(urlfinder, "CLIToolRunner", _Runner)
    client = urlfinder.UrlfinderClient()
    collected = client.collect("example.com")
    args = client._runner.ran["args"]
    assert "-stats" in args
    assert args[args.index("-timeout") + 1] == str(urlfinder.REQUEST_SECONDS)
    assert client._runner.ran["silent"] is False
    assert collected == Collected(
        urls=["https://a.example.com/x"], failed=["commoncrawl", "waybackarchive"]
    )


def _discover(monkeypatch, collected: Collected) -> ProviderResult:
    built: list[dict] = []

    class _Client:
        def __init__(self, **kwargs):
            built.append(kwargs)

        def collect(self, _domain):
            return collected

    monkeypatch.setattr(archive, "UrlfinderClient", _Client)
    context = ProviderContext(
        session=None,
        scan_id=None,
        hosts=[],
        apex_domains=["vulnweb.com"],
        cfg=None,
        transport=SimpleNamespace(timeout=15),
        resolved=SimpleNamespace(
            tool_args=lambda _tool: [], excluded_subdomains=[], excluded_ips=[]
        ),
        net=SimpleNamespace(proxy_url=None),
    )
    result = ProviderResult(source=ArchiveProvider.source)
    ArchiveProvider(context).discover(result)
    assert "timeout" not in built[0]
    return result


def test_archives_that_did_not_answer_fail_the_source(monkeypatch):
    result = _discover(
        monkeypatch, Collected(urls=[], failed=["waybackarchive", "commoncrawl"])
    )
    assert result.status == CoverageStatus.FAILED.value
    assert result.error == "Archives did not answer: commoncrawl, waybackarchive."
    assert result.errors == 2


def test_urls_from_one_archive_complete_the_source(monkeypatch):
    result = _discover(
        monkeypatch,
        Collected(urls=["http://testphp.vulnweb.com/a.php"], failed=["commoncrawl"]),
    )
    assert result.status == CoverageStatus.COMPLETED.value
    assert result.error is None
    assert result.errors == 1
    assert [o.url for o in result.observations] == ["http://testphp.vulnweb.com/a.php"]
