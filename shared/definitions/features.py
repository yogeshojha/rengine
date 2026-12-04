"""Features an administrator grants to standard users."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from shared.definitions.mode_features import CAP_BOUNTY_PROGRAMS, capabilities_for
from shared.enums.notification import NotificationType


class Feature(StrEnum):
    SCANS = "scans"
    SCAN_SETUP = "scan_setup"
    TRIPWIRES = "tripwires"
    TARGETS = "targets"
    TRIAGE = "triage"
    DELETE = "delete"
    SECRETS = "secrets"
    REPORTING = "reporting"
    ISSUES = "issues"
    BURP = "burp"
    AI = "ai"
    TOOLBOX = "toolbox"
    BOUNTY_HUB = "bounty_hub"
    REMOTE_CONTROL = "remote_control"
    API_ACCESS = "api_access"


class FeatureGroup(StrEnum):
    SCANS = "scans"
    RESULTS = "results"
    OUTPUT = "output"
    TOOLS = "tools"
    INSTANCE = "instance"


GROUP_LABELS: dict[FeatureGroup, str] = {
    FeatureGroup.SCANS: "Scans",
    FeatureGroup.RESULTS: "Results",
    FeatureGroup.OUTPUT: "Output",
    FeatureGroup.TOOLS: "Tools",
    FeatureGroup.INSTANCE: "Instance",
}


@dataclass(frozen=True)
class FeatureSpec:
    key: Feature
    label: str
    help: str
    group: FeatureGroup
    capability: str | None = None
    default: bool = True
    # set only on a feature added after the first release
    granted_with: Feature | None = None


FEATURES: tuple[FeatureSpec, ...] = (
    FeatureSpec(
        Feature.SCANS,
        "Scanning",
        "Start, rescan, pause, resume and cancel scans. Run schedules and active toolbox lookups.",
        FeatureGroup.SCANS,
    ),
    FeatureSpec(
        Feature.SCAN_SETUP,
        "Scan setup",
        "Create, edit and delete engines, contexts and schedules.",
        FeatureGroup.SCANS,
    ),
    FeatureSpec(
        Feature.TRIPWIRES,
        "Tripwire editing",
        "Create, edit and delete tripwires.",
        FeatureGroup.SCANS,
    ),
    FeatureSpec(
        Feature.TARGETS,
        "Target editing",
        "Add, import and edit targets, seeds, tags and organizations. Refresh lookups.",
        FeatureGroup.RESULTS,
    ),
    FeatureSpec(
        Feature.TRIAGE,
        "Triage",
        "Triage findings, review lookalikes, cloud storage, estate candidates and exposures, and write notes.",
        FeatureGroup.RESULTS,
    ),
    FeatureSpec(
        Feature.DELETE,
        "Deletion",
        "Delete scans, targets, seeds and result rows.",
        FeatureGroup.RESULTS,
    ),
    FeatureSpec(
        Feature.SECRETS,
        "Secret values",
        "Read extracted secret values in tables, sheets, exports and reports.",
        FeatureGroup.RESULTS,
    ),
    FeatureSpec(
        Feature.REPORTING,
        "Reporting",
        "Exports, reports and report templates.",
        FeatureGroup.OUTPUT,
    ),
    FeatureSpec(
        Feature.ISSUES,
        "Issue filing",
        "File, retry and unlink tracker issues.",
        FeatureGroup.OUTPUT,
    ),
    FeatureSpec(
        Feature.BURP,
        "Burp Suite",
        "Send stored requests to Burp Suite.",
        FeatureGroup.OUTPUT,
    ),
    FeatureSpec(
        Feature.AI,
        "AI",
        "Ask, Investigate, report narratives, asset judgement and rule suggestions.",
        FeatureGroup.TOOLS,
        default=False,
    ),
    FeatureSpec(
        Feature.TOOLBOX,
        "Toolbox",
        "Toolbox lookups and reverse WHOIS, IP and nameserver searches.",
        FeatureGroup.TOOLS,
    ),
    FeatureSpec(
        Feature.BOUNTY_HUB,
        "Bounty Hub",
        "Programs, earnings, imports and program watches.",
        FeatureGroup.INSTANCE,
        capability=CAP_BOUNTY_PROGRAMS,
        default=False,
    ),
    FeatureSpec(
        Feature.REMOTE_CONTROL,
        "Remote control",
        "Commands from a paired chat.",
        FeatureGroup.INSTANCE,
        default=False,
    ),
    FeatureSpec(
        Feature.API_ACCESS,
        "API access",
        "Access keys for the API.",
        FeatureGroup.INSTANCE,
    ),
)

SPECS: dict[Feature, FeatureSpec] = {spec.key: spec for spec in FEATURES}

DEFAULT_FEATURES: tuple[Feature, ...] = tuple(f.key for f in FEATURES if f.default)

# the catalog at the first release, frozen
INITIAL_FEATURES: tuple[str, ...] = (
    "scans",
    "scan_setup",
    "tripwires",
    "targets",
    "triage",
    "delete",
    "secrets",
    "reporting",
    "issues",
    "burp",
    "ai",
    "toolbox",
    "bounty_hub",
    "remote_control",
    "api_access",
)

SELF = "this account"
NOT_GRANTED = "{label} is not granted to this account."
NOT_GRANTED_TO = "{label} is not granted to {subject}."
ACCOUNT_INACTIVE = "{subject} is inactive."
ACCOUNT_MISSING = "{subject} does not exist."
NO_PROJECT_ACCESS = "{subject} has no access to this project."
SECRETS_MASKED = "Secret values are masked for this account."
EVERY_FEATURE_HELD = "Administrators hold every feature."

NOTIFICATION_FEATURE: dict[NotificationType, Feature] = {
    NotificationType.INTEGRATION: Feature.BOUNTY_HUB,
    NotificationType.WATCH: Feature.BOUNTY_HUB,
}


def withheld_notifications(held: Iterable[Feature]) -> frozenset[NotificationType]:
    """Notification types the held features do not show."""
    have = set(held)
    return frozenset(t for t, f in NOTIFICATION_FEATURE.items() if f not in have)


def label(feature: Feature) -> str:
    return SPECS[feature].label


def not_granted(feature: Feature, subject: str = SELF) -> str:
    if subject == SELF:
        return NOT_GRANTED.format(label=label(feature))
    return NOT_GRANTED_TO.format(label=label(feature), subject=subject)


def sentence(template: str, subject: str) -> str:
    """The template with its subject, capitalised as the start of a sentence."""
    text = template.format(subject=subject)
    return text[:1].upper() + text[1:]


def offered(mode: str | None) -> tuple[FeatureSpec, ...]:
    """The features the instance mode offers, in display order."""
    held = set(capabilities_for(mode))
    return tuple(f for f in FEATURES if f.capability is None or f.capability in held)


def in_order(features: Iterable[Feature]) -> list[Feature]:
    held = set(features)
    return [f.key for f in FEATURES if f.key in held]


def normalize(values: Iterable[object] | None) -> list[Feature]:
    """Known features alone, once each, in display order."""
    held: set[Feature] = set()
    for value in values or ():
        try:
            held.add(Feature(value))
        except (ValueError, TypeError):
            continue
    return in_order(held)


def stored(values: Iterable[object] | None) -> list[str]:
    """The column value for these features."""
    return [f.value for f in normalize(values)]
