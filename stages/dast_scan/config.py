from __future__ import annotations

from pydantic import Field, field_validator

from shared.definitions.scan_surface import MAX_REQUESTS, MAX_REQUESTS_PER_ORIGIN
from shared.definitions.vulnerabilities import (
    DAST_SCANNER_LABELS,
    DAST_SCANNERS,
    DEFAULT_SCANNERS,
    DEFAULT_SEVERITIES,
    SEVERITY_LABELS,
    SEVERITY_ORDER,
    reject_unknown,
)
from stages.config import StageConfig, advanced


class DastScanConfig(StageConfig):
    enabled: bool = Field(
        default=False,
        title="Fuzz discovered requests",
        description="Send payloads to the parameters this scan discovered.",
    )
    scanners: list[str] = Field(
        default_factory=lambda: list(DEFAULT_SCANNERS),
        title="Fuzzers",
        description="Tools that fuzz a request.",
        json_schema_extra={
            "options": list(DAST_SCANNERS),
            "option_labels": dict(DAST_SCANNER_LABELS),
        },
    )
    severities: list[str] = Field(
        default_factory=lambda: list(DEFAULT_SEVERITIES),
        title="Severities",
        description="Severities to run.",
        json_schema_extra={
            "options": list(SEVERITY_ORDER),
            "option_labels": dict(SEVERITY_LABELS),
            "widget": "severity",
        },
    )
    directories: bool = Field(
        default=False,
        title="Directory exposure templates",
        description="Tests discovered directories for exposed files and data.",
    )
    headless: bool = Field(
        default=False,
        title="Browser fuzzing",
        description="Enables fuzzing templates that require a rendered page.",
    )
    max_minutes: int = Field(
        default=30,
        ge=0,
        le=1440,
        title="Time budget (min)",
        description="Time limit for starting new batches, in minutes. Zero uses the system limit.",
    )
    max_requests_per_origin: int = advanced(
        MAX_REQUESTS_PER_ORIGIN,
        ge=1,
        le=1000,
        title="Requests per origin",
        description="Parameter sets fuzzed per origin at most.",
    )
    max_requests: int = advanced(
        MAX_REQUESTS,
        ge=1,
        le=20000,
        title="Request budget",
        description="Parameter sets fuzzed in one scan at most.",
    )

    @field_validator("severities")
    @classmethod
    def _known_severities(cls, value: list[str]) -> list[str]:
        return reject_unknown(value, SEVERITY_ORDER, "severity")
