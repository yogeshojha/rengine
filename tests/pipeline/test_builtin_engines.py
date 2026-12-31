from __future__ import annotations

from types import SimpleNamespace

import pytest

from shared.definitions.builtin_engines import (
    BUILTIN_ENGINES,
    ENDPOINT_SUPPORT,
    SUBDOMAIN_CAPABILITIES,
    SUBDOMAIN_STAGE,
    VULNERABILITY_CAPABILITIES,
    VULNERABILITY_SURFACE,
)
from shared.definitions.default_engine import (
    DEFAULT_ENGINE_KEY,
    DEFAULT_VULN_SCANNERS,
    MAX_BUILTIN_KEY,
    VULNERABILITY_STAGE,
    default_engine_stages,
)
from shared.definitions.vulnerabilities import Surface
from shared.enums.scan import Intensity, StageRole
from shared.models.scan_context import MAX_DESCRIPTION
from shared.models.scan_engine import MAX_ENGINE_NAME
from shared.services.scan_resolve import merge_engine_context
from stages.presets import DEEP_SUBDOMAINS, PRESETS, Preset, preset_stages
from stages.registry import stage_by_name, stages
from stages.url_discovery.config import PROVIDERS

pytestmark = pytest.mark.pipeline

BY_KEY = {spec.key: spec for spec in BUILTIN_ENGINES}


def _resolved(key: str, target: str = "example.com", target_type: str = "domain"):
    spec = BY_KEY[key]
    engine = SimpleNamespace(
        name=spec.name,
        intensity=spec.intensity,
        global_headers=[],
        stages=spec.stages(),
        tool_options={},
        transport_overrides={},
    )
    return merge_engine_context(engine, None, target, target_type)


def _capabilities(resolved) -> set[str]:
    return {
        spec.name
        for spec in stages()
        if spec.role == StageRole.CAPABILITY.value
        and not spec.catalog_hidden
        and resolved.stage(spec.name)["enabled"]
    }


def test_keys_and_names_are_unique_and_bounded():
    assert BUILTIN_ENGINES[0].key == DEFAULT_ENGINE_KEY
    assert len(BY_KEY) == len(BUILTIN_ENGINES)
    assert len({spec.name for spec in BUILTIN_ENGINES}) == len(BUILTIN_ENGINES)
    for spec in BUILTIN_ENGINES:
        assert 0 < len(spec.key) <= MAX_BUILTIN_KEY
        assert 0 < len(spec.name) <= MAX_ENGINE_NAME
        assert 0 < len(spec.description) <= MAX_DESCRIPTION


@pytest.mark.parametrize("spec", BUILTIN_ENGINES, ids=lambda spec: spec.key)
def test_every_setting_names_a_field_of_a_catalogued_stage(spec):
    known = stage_by_name()
    for name, settings in spec.stages().items():
        stage = known[name]
        assert not stage.catalog_hidden
        assert set(settings) <= set(stage.config_model.model_fields)
        stage.config_model(**{**stage.defaults, **settings})


def test_the_default_engine_keeps_its_stages():
    assert BY_KEY[DEFAULT_ENGINE_KEY].stages() == default_engine_stages()


def test_passive_recon_sends_nothing_to_the_target():
    resolved = _resolved("passive_recon")
    assert resolved.intensity == Intensity.PASSIVE.value
    for spec in stages():
        if spec.touches_target and not spec.passive_capable:
            assert resolved.stage(spec.name)["enabled"] is False, spec.name


def test_preset_engines_carry_the_preset():
    for key, preset in (("passive_recon", Preset.PASSIVE), ("full_sweep", Preset.FULL)):
        spec = next(p for p in PRESETS if p.name == preset.value)
        engine = BY_KEY[key]
        assert (engine.name, engine.description, engine.intensity) == (
            spec.title,
            spec.description,
            spec.intensity,
        )
        assert engine.stages() == preset_stages(spec.name)


def test_subdomain_discovery_runs_its_capabilities_alone():
    resolved = _resolved("subdomain_discovery")
    assert _capabilities(resolved) == SUBDOMAIN_CAPABILITIES
    subdomains = resolved.stage(SUBDOMAIN_STAGE)
    assert {name: subdomains[name] for name in DEEP_SUBDOMAINS} == DEEP_SUBDOMAINS


def test_vulnerability_scan_runs_its_capabilities_alone():
    resolved = _resolved("vulnerability_scan")
    assert _capabilities(resolved) == VULNERABILITY_CAPABILITIES
    assert resolved.stage(VULNERABILITY_STAGE)["surface"] == VULNERABILITY_SURFACE
    assert resolved.stage(VULNERABILITY_STAGE)["scanners"] == list(
        DEFAULT_VULN_SCANNERS
    )


@pytest.mark.parametrize("key", ["subdomain_discovery", "vulnerability_scan"])
def test_endpoint_verification_is_off_without_url_discovery(key):
    resolved = _resolved(key)
    assert resolved.stage("url_discovery")["enabled"] is False
    assert resolved.stage(ENDPOINT_SUPPORT)["enabled"] is False


def test_full_sweep_enables_every_stage_and_source():
    resolved = _resolved("full_sweep")
    for spec in stages():
        if not spec.catalog_hidden:
            assert resolved.stage(spec.name)["enabled"] is True, spec.name
    assert resolved.stage("url_discovery")["providers"] == list(PROVIDERS)
    assert resolved.stage(VULNERABILITY_STAGE)["surface"] == Surface.FULL.value
    subdomains = resolved.stage(SUBDOMAIN_STAGE)
    assert {name: subdomains[name] for name in DEEP_SUBDOMAINS} == DEEP_SUBDOMAINS
