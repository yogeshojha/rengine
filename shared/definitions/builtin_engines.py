"""The built-in engines every project starts with."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from shared.definitions.default_engine import (
    DEFAULT_ENGINE_DESCRIPTION,
    DEFAULT_ENGINE_INTENSITY,
    DEFAULT_ENGINE_KEY,
    DEFAULT_ENGINE_NAME,
    VULNERABILITY_STAGE,
    default_engine_stages,
)
from shared.definitions.vulnerabilities import Surface
from shared.enums.scan import Intensity, StageRole
from stages.presets import DEEP_SUBDOMAINS, PRESETS, Preset, preset_stages

SUBDOMAIN_STAGE = "subdomain_discovery"
SUBDOMAIN_CAPABILITIES = frozenset({SUBDOMAIN_STAGE, "screenshot"})
VULNERABILITY_CAPABILITIES = frozenset(
    {
        SUBDOMAIN_STAGE,
        "host_discovery",
        "port_scan",
        VULNERABILITY_STAGE,
        "secret_mining",
    }
)
VULNERABILITY_SURFACE = Surface.SERVICES.value
ENDPOINT_SUPPORT = "endpoint_probe"


@dataclass(frozen=True)
class BuiltinEngine:
    key: str
    name: str
    description: str
    intensity: str
    stages: Callable[[], dict[str, dict]]


def capability_stages(enabled: frozenset[str]) -> dict[str, dict]:
    """Switch every capability stage on or off, naming only those that leave their default."""
    from stages.registry import stages  # noqa: PLC0415

    return {
        spec.name: {"enabled": spec.name in enabled}
        for spec in stages()
        if spec.role == StageRole.CAPABILITY.value
        and not (spec.catalog_hidden or spec.always_on)
        and (spec.name in enabled) != spec.defaults["enabled"]
    }


def _subdomain_stages() -> dict[str, dict]:
    return {
        **capability_stages(SUBDOMAIN_CAPABILITIES),
        SUBDOMAIN_STAGE: dict(DEEP_SUBDOMAINS),
        ENDPOINT_SUPPORT: {"enabled": False},
    }


def _vulnerability_stages() -> dict[str, dict]:
    return {
        **capability_stages(VULNERABILITY_CAPABILITIES),
        ENDPOINT_SUPPORT: {"enabled": False},
        VULNERABILITY_STAGE: {
            **default_engine_stages()[VULNERABILITY_STAGE],
            "surface": VULNERABILITY_SURFACE,
        },
    }


def _from_preset(key: str, preset: Preset) -> BuiltinEngine:
    spec = next(p for p in PRESETS if p.name == preset.value)
    return BuiltinEngine(
        key,
        spec.title,
        spec.description,
        spec.intensity,
        partial(preset_stages, spec.name),
    )


BUILTIN_ENGINES: tuple[BuiltinEngine, ...] = (
    BuiltinEngine(
        DEFAULT_ENGINE_KEY,
        DEFAULT_ENGINE_NAME,
        DEFAULT_ENGINE_DESCRIPTION,
        DEFAULT_ENGINE_INTENSITY,
        default_engine_stages,
    ),
    _from_preset("passive_recon", Preset.PASSIVE),
    BuiltinEngine(
        "subdomain_discovery",
        "Subdomain Discovery",
        "Subdomain discovery with zone transfer, bruteforce and permutations, and screenshots of web assets.",
        Intensity.NORMAL.value,
        _subdomain_stages,
    ),
    BuiltinEngine(
        "vulnerability_scan",
        "Vulnerability Scan",
        "Port scan and Nuclei vulnerability scanning of web assets and network services.",
        Intensity.NORMAL.value,
        _vulnerability_stages,
    ),
    _from_preset("full_sweep", Preset.FULL),
)

__all__ = [
    "BUILTIN_ENGINES",
    "ENDPOINT_SUPPORT",
    "SUBDOMAIN_CAPABILITIES",
    "VULNERABILITY_CAPABILITIES",
    "VULNERABILITY_SURFACE",
    "BuiltinEngine",
    "capability_stages",
]
