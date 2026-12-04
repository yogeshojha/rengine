from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from shared.definitions.features import (
    DEFAULT_FEATURES,
    EVERY_FEATURE_HELD,
    FEATURES,
    GROUP_LABELS,
    INITIAL_FEATURES,
    NOT_GRANTED,
    NOT_GRANTED_TO,
    NOTIFICATION_FEATURE,
    SECRETS_MASKED,
    SELF,
    Feature,
    FeatureGroup,
    normalize,
    not_granted,
    offered,
    stored,
)
from shared.definitions.mode_features import CAP_BOUNTY_PROGRAMS
from shared.enums.instance import InstanceMode
from shared.enums.notification import NotificationType

pytestmark = pytest.mark.grammar

MIRROR = Path("/app/frontend-config/features.ts")
CAPABILITIES = Path("/app/frontend-config/capabilities.ts")
VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "d4e5f6a7b8c9"


def _const_object(text: str, name: str) -> dict[str, str]:
    block = re.search(rf"export const {name} = \{{(.*?)\}} as const;", text, re.S)
    assert block, f"{name} is missing from the mirror"
    return dict(re.findall(r"(\w+): '([^']*)'", block.group(1)))


def _mirror() -> list[dict[str, str]]:
    text = MIRROR.read_text()
    block = re.search(
        r"export const FEATURES: readonly FeatureSpec\[\] = \[(.*?)\n\];", text, re.S
    )
    assert block, "FEATURES is missing from the mirror"
    keys = _const_object(text, "Feature")
    groups = _const_object(text, "FeatureGroup")
    capabilities = _const_object(CAPABILITIES.read_text(), "Capability")
    rows = []
    for body in re.findall(r"\{\n(.*?)\n\t\}", block.group(1), re.S):
        fields = dict(re.findall(r"(\w+): ([^\n]*?),?$", body, re.M))
        capability = fields["capability"]
        rows.append(
            {
                "key": keys[fields["key"].removeprefix("Feature.")],
                "label": fields["label"].strip("'"),
                "help": fields["help"].strip("'"),
                "group": groups[fields["group"].removeprefix("FeatureGroup.")],
                "capability": (
                    None
                    if capability == "null"
                    else capabilities[capability.removeprefix("Capability.")]
                ),
                "default": fields["default"] == "true",
            }
        )
    return rows


def _snapshot() -> list[dict[str, object]]:
    return [
        {
            "key": spec.key.value,
            "label": spec.label,
            "help": spec.help,
            "group": spec.group.value,
            "capability": spec.capability,
            "default": spec.default,
        }
        for spec in FEATURES
    ]


# ---------- mirror ----------


def test_the_mirror_matches_the_catalog():
    assert _mirror() == _snapshot()


def test_the_mirror_names_every_key_and_group():
    text = MIRROR.read_text()
    assert _const_object(text, "Feature") == {f.name: f.value for f in Feature}
    assert _const_object(text, "FeatureGroup") == {
        g.name: g.value for g in FeatureGroup
    }
    labels = re.findall(r"\{ key: FeatureGroup\.(\w+), label: '([^']*)' \}", text)
    assert [(FeatureGroup[name], label) for name, label in labels] == list(
        GROUP_LABELS.items()
    )


def test_the_mirror_words_refusals_the_same():
    text = MIRROR.read_text()
    assert NOT_GRANTED.replace("{label}", "${label}") in text
    assert (
        NOT_GRANTED_TO.replace("{label}", "${label}").replace("{subject}", "${subject}")
        in text
    )
    assert f"SECRETS_MASKED = '{SECRETS_MASKED}'" in text
    assert f"EVERY_FEATURE_HELD = '{EVERY_FEATURE_HELD}'" in text


# ---------- catalog ----------


def test_every_feature_has_one_spec_and_a_labelled_group():
    assert [spec.key for spec in FEATURES] == list(Feature)
    assert set(GROUP_LABELS) == set(FeatureGroup)
    assert {spec.group for spec in FEATURES} <= set(GROUP_LABELS)


def test_a_label_reads_as_the_subject_of_a_refusal():
    assert not_granted(Feature.SCANS) == "Scanning is not granted to this account."
    assert not_granted(Feature.SCANS, "the schedule creator") == (
        "Scanning is not granted to the schedule creator."
    )
    assert NOT_GRANTED_TO.replace("{subject}", SELF) == NOT_GRANTED
    for spec in FEATURES:
        assert spec.label[:1].isupper()
        assert not spec.label.endswith(".")
        assert spec.help.endswith(".")


def test_new_users_hold_all_but_ai_bounty_hub_and_remote_control():
    assert set(Feature) - set(DEFAULT_FEATURES) == {
        Feature.AI,
        Feature.BOUNTY_HUB,
        Feature.REMOTE_CONTROL,
    }


def test_bounty_hub_is_offered_in_bug_bounty_mode_alone():
    bounty = {spec.key for spec in offered(InstanceMode.BUG_BOUNTY.value)}
    corporate = {spec.key for spec in offered(InstanceMode.CORPORATE.value)}
    assert bounty == set(Feature)
    assert corporate == set(Feature) - {Feature.BOUNTY_HUB}
    assert {spec.key for spec in offered(None)} == bounty
    assert next(s for s in FEATURES if s.key is Feature.BOUNTY_HUB).capability == (
        CAP_BOUNTY_PROGRAMS
    )


def test_normalize_drops_unknown_keys_and_keeps_display_order():
    assert normalize(["toolbox", "later", "scans", "scans", None, 3, ["ai"]]) == [
        Feature.SCANS,
        Feature.TOOLBOX,
    ]
    assert normalize(None) == []
    assert stored([Feature.AI, "scans"]) == ["scans", "ai"]
    assert all(type(value) is str for value in stored(DEFAULT_FEATURES))


def test_bounty_notifications_need_bounty_hub():
    assert NOTIFICATION_FEATURE == {
        NotificationType.INTEGRATION: Feature.BOUNTY_HUB,
        NotificationType.WATCH: Feature.BOUNTY_HUB,
    }


def test_every_feature_was_in_the_first_release_or_names_its_grant():
    first = set(INITIAL_FEATURES)
    for spec in FEATURES:
        assert spec.key.value in first or spec.granted_with is not None, spec.key


# ---------- migration ----------


def _migration():
    path = next(VERSIONS.glob(f"*_{MIGRATION}_*.py"))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_grants_the_defaults_of_this_release():
    granted = _migration().GRANTED
    defaults = [f.value for f in DEFAULT_FEATURES]
    assert granted == defaults
    assert stored(granted) == granted
