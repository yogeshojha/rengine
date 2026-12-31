from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from shared.definitions.endpoints import EndpointSource
from shared.definitions.vulnerabilities import Surface
from shared.enums.scan import Intensity
from stages.url_discovery.config import DEFAULT_PROVIDERS, PROVIDERS

DEEP_SUBDOMAINS: Mapping[str, bool] = {
    "zone_transfer": True,
    "bruteforce": True,
    "permutations": True,
}


class Preset(StrEnum):
    STANDARD = "standard"
    PASSIVE = "passive"
    FULL = "full"
    BLANK = "blank"


@dataclass(frozen=True)
class PresetSpec:
    name: str
    title: str
    description: str
    intensity: str = Intensity.NORMAL.value
    settings: Mapping[str, Mapping] = field(default_factory=dict)


PRESETS: tuple[PresetSpec, ...] = (
    PresetSpec(
        Preset.STANDARD.value,
        "Standard Recon",
        "Every stage at its default settings.",
    ),
    PresetSpec(
        Preset.PASSIVE.value,
        "Passive Recon",
        "Only stages that send no traffic to the target.",
        Intensity.PASSIVE.value,
        {
            "url_discovery": {
                "providers": [*DEFAULT_PROVIDERS, EndpointSource.ARCHIVE.value]
            }
        },
    ),
    PresetSpec(
        Preset.FULL.value,
        "Full Sweep",
        "Every stage and every discovery source enabled.",
        settings={
            "subdomain_discovery": DEEP_SUBDOMAINS,
            "url_discovery": {"providers": list(PROVIDERS)},
            "vulnerability_scan": {"surface": Surface.FULL.value},
        },
    ),
    PresetSpec(
        Preset.BLANK.value,
        "Blank",
        "Always-on stages only.",
    ),
)


def preset_stages(name: str) -> dict[str, dict]:
    from stages.registry import stages  # noqa: PLC0415

    chosen: dict[str, dict] = {}
    if name != Preset.STANDARD.value:
        chosen = {
            spec.name: {"enabled": _enabled(name, spec)}
            for spec in stages()
            if not (spec.catalog_hidden or spec.always_on)
            and _enabled(name, spec) != spec.defaults["enabled"]
        }
    preset = next(p for p in PRESETS if p.name == name)
    for stage, values in preset.settings.items():
        chosen[stage] = {**chosen.get(stage, {}), **values}
    return chosen


def _enabled(preset: str, spec) -> bool:
    if preset == Preset.FULL.value:
        return True
    if preset == Preset.BLANK.value:
        return False
    return not spec.touches_target or spec.passive_capable
