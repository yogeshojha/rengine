from __future__ import annotations

from types import SimpleNamespace

import pytest

from shared.enums.scan import Intensity
from shared.services.endpoint_inventory import EndpointObservation
from stages.url_discovery.config import UrlDiscoveryConfig
from stages.url_discovery.providers import URL_PROVIDERS, ProviderContext
from stages.url_discovery.providers.archive import ArchiveProvider
from stages.url_discovery.providers.base import ProviderResult
from stages.url_discovery.stage import UrlDiscoveryStage, _hostless

pytestmark = pytest.mark.pipeline

_ARCHIVE = ArchiveProvider.source
_NO_ASSET = "No live web asset to read."
_PASSIVE = "This source sends requests to the target. A passive scan does not run it."


def _collect(monkeypatch, *, passive: bool):
    def run(self):
        return ProviderResult(
            source=self.source,
            observations=[EndpointObservation(url="https://octopus.com/docs")],
        )

    monkeypatch.setattr(ArchiveProvider, "run", run)
    context = ProviderContext(
        session=None,
        scan_id=None,
        hosts=[],
        apex_domains=["octopus.com"],
        cfg=None,
        transport=None,
        resolved=None,
        net=None,
    )
    coverage: list = []
    stage = SimpleNamespace(
        _check_abort=lambda: None, session=SimpleNamespace(commit=lambda: None)
    )
    results = UrlDiscoveryStage._collect(
        stage, list(URL_PROVIDERS), context, passive, coverage, lambda: None
    )
    return results, {row.source: row.error for row in coverage}


def test_the_archive_is_the_one_source_that_needs_no_web_asset():
    assert [s for s in URL_PROVIDERS if _hostless(s)] == [_ARCHIVE]
    assert not any(_hostless(s) for s in UrlDiscoveryConfig().providers)


def test_a_passive_run_with_no_web_asset_reads_the_archive(monkeypatch):
    results, skipped = _collect(monkeypatch, passive=True)
    assert [r.source for r in results] == [_ARCHIVE]
    assert [o.url for o in results[0].observations] == ["https://octopus.com/docs"]
    for source, provider in URL_PROVIDERS.items():
        if source == _ARCHIVE:
            assert source not in skipped
        else:
            assert skipped[source] == (
                _PASSIVE if provider.touches_target else _NO_ASSET
            )


def test_a_run_with_no_live_web_asset_still_reads_the_archive(monkeypatch):
    results, skipped = _collect(monkeypatch, passive=False)
    assert [r.source for r in results] == [_ARCHIVE]
    assert skipped == {s: _NO_ASSET for s in URL_PROVIDERS if s != _ARCHIVE}


def _runs(intensity: str, providers: list[str]) -> bool:
    stage = SimpleNamespace(
        cfg=UrlDiscoveryConfig(providers=providers),
        ctx=SimpleNamespace(resolved=SimpleNamespace(intensity=intensity)),
    )
    return UrlDiscoveryStage.should_run(stage)


def test_a_passive_run_with_no_source_it_may_read_is_not_scanned():
    defaults = UrlDiscoveryConfig().providers
    assert not _runs(Intensity.PASSIVE.value, defaults)
    assert _runs(Intensity.PASSIVE.value, [*defaults, _ARCHIVE])
    assert _runs(Intensity.NORMAL.value, defaults)
