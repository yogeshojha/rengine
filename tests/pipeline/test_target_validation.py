from __future__ import annotations

import pytest

from shared.enums.target import TargetType
from shared.utils.validation import (
    MAX_ASN,
    dns_lookup_name,
    normalize_target_value,
    unrecognised_target,
    validate_target,
)

pytestmark = pytest.mark.pipeline


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("EXAMPLE.COM", "example.com"),
        ("Example.Com", "example.com"),
        ("*.Example.COM", "example.com"),
        ("  Example.com.  ", "example.com"),
        ("AS13335", "as13335"),
    ],
)
def test_a_host_folds_to_one_value(raw, expected):
    assert normalize_target_value(raw) == expected


def test_a_url_keeps_the_case_of_its_path():
    value = normalize_target_value("HTTPS://Example.COM/Artists.php?Artist=One")

    assert value == "https://example.com/Artists.php?Artist=One"


def test_a_url_keeps_its_userinfo():
    assert normalize_target_value("https://User:PaSS@Example.com/") == (
        "https://User:PaSS@example.com/"
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("example.com", TargetType.DOMAIN),
        ("AS13335", TargetType.ASN),
        (f"AS{MAX_ASN}", TargetType.ASN),
        ("1.1.1.1", TargetType.IP),
        ("2606:4700:4700::1111", TargetType.IP),
        ("192.168.1.0/24", TargetType.IP_RANGE),
        ("10.0.0.0/8", TargetType.IP_RANGE),
        ("https://example.com/a", TargetType.URL),
    ],
)
def test_a_scannable_target_is_recognised(value, expected):
    assert validate_target(value) is expected


@pytest.mark.parametrize(
    "value",
    [
        "0.0.0.0/0",
        "::/0",
        "127.0.0.1",
        "127.0.0.0/8",
        "126.0.0.0/7",
        "169.252.0.0/14",
        "fc00::/6",
        "169.254.169.254",
        "::1",
        "224.0.0.1",
        "AS0",
        f"AS{MAX_ASN + 1}",
        "AS99999999999999999999",
    ],
)
def test_an_out_of_bounds_target_is_refused(value):
    assert validate_target(value) is None


def test_a_private_range_stays_available_for_corporate_estates():
    assert validate_target("10.0.0.0/8") is TargetType.IP_RANGE


def test_the_default_route_says_what_is_wrong():
    assert unrecognised_target("0.0.0.0/0") == (
        "0.0.0.0/0 covers every address. Enter a narrower range."
    )


def test_an_out_of_range_asn_says_the_range():
    assert unrecognised_target("AS99999999999999999999") == (
        f"AS99999999999999999999 is out of range. An AS number runs from 1 to {MAX_ASN}."
    )


@pytest.mark.parametrize(
    "value",
    [
        "http://127.0.0.1:8000/",
        "http://169.254.169.254/latest/meta-data/",
        "https://user@127.0.0.1/",
        "http://[::1]/",
        "http://[::ffff:169.254.169.254]/",
        "http://[fe80::1]/",
        "http://100.100.100.200/latest/meta-data/",
        "http://[fd00:ec2::254]/",
        "100.100.100.200",
        "fd00:ec2::254",
    ],
)
def test_an_out_of_bounds_address_is_refused_in_any_spelling(value):
    assert validate_target(value) is None


@pytest.mark.parametrize(
    "value",
    [
        "http://10.0.0.5/",
        "http://192.168.1.10:8080/admin",
        "http://100.100.100.1/",
        "http://[fd00::10]/",
        "https://8.8.8.8/",
        "https://example.com/a",
    ],
)
def test_a_url_on_private_or_public_space_stays_a_target(value):
    assert validate_target(value) is TargetType.URL


def test_a_range_around_a_metadata_address_stays_a_target():
    assert validate_target("100.64.0.0/10") is TargetType.IP_RANGE


def test_a_refused_url_says_what_is_out_of_scope():
    shown = "http://169.254.169.254/latest/meta-data/"
    assert unrecognised_target(shown).startswith(f"{shown} is out of scope.")


def test_reserved_space_says_what_is_out_of_scope():
    assert "Loopback, link-local, multicast" in unrecognised_target("127.0.0.1")


def test_plain_nonsense_still_gets_the_format_hint():
    assert "Unrecognised target" in unrecognised_target("not a target at all")


@pytest.mark.parametrize(
    ("value", "kind", "expected"),
    [
        ("example.com", TargetType.DOMAIN, "example.com"),
        ("https://Shop.Example.com:8443/a?b=1", TargetType.URL, "shop.example.com"),
        ("https://user:pw@example.com./path", TargetType.URL, "example.com"),
        ("https://192.0.2.5/admin", TargetType.URL, None),
        ("http://[2001:db8::1]:8080/", TargetType.URL, None),
        ("192.0.2.5", TargetType.IP, None),
        ("AS13335", TargetType.ASN, None),
    ],
)
def test_dns_enrichment_resolves_the_host_of_a_hostname_target(value, kind, expected):
    assert dns_lookup_name(value, kind) == expected
