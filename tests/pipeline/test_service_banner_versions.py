from __future__ import annotations

import pytest

from shared.definitions.software import PRODUCTS_BY_KEY
from shared.utils.software import banner_distro, normalize_product, version_key
from tools.banner.signatures import identify

pytestmark = pytest.mark.pipeline


@pytest.mark.parametrize(
    ("banner", "product", "version"),
    [
        (b"SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.20\r\n", "OpenSSH", "9.6p1"),
        (b"SSH-2.0-OpenSSH_7.4\r\n", "OpenSSH", "7.4"),
        (b"SSH-2.0-OpenSSH_9.2p1 Debian-2+deb12u3\r\n", "OpenSSH", "9.2p1"),
        (b"SSH-1.99-OpenSSH_3.9p1\r\n", "OpenSSH", "3.9p1"),
        (b"SSH-2.0-dropbear_2022.83\r\n", "dropbear", "2022.83"),
    ],
)
def test_ssh_banner_splits_software_and_release(
    banner: bytes, product: str, version: str
) -> None:
    found = identify(banner, "ssh")
    assert found["service"] == "ssh"
    assert found["product"] == product
    assert found["version"] == version


@pytest.mark.parametrize(
    ("banner", "product"),
    [
        (b"SSH-2.0-Go\r\n", "Go"),
        (b"SSH-2.0-OpenSSH_for_Windows_9.5\r\n", "OpenSSH_for_Windows_9.5"),
    ],
)
def test_ssh_banner_without_a_plain_release_keeps_the_name(
    banner: bytes, product: str
) -> None:
    found = identify(banner, "ssh")
    assert found["product"] == product
    assert "version" not in found


def test_the_ssh_product_reaches_the_nvd_pair() -> None:
    spec = PRODUCTS_BY_KEY[normalize_product("OpenSSH")]
    assert (spec.vendor, spec.product) == ("openbsd", "openssh")


def test_a_portable_release_sorts_after_its_base() -> None:
    # NVD files 9.6p1 as 9.6; the fix 9.8p1 must not land inside a range ending at 9.8
    assert version_key("9.6p1") > version_key("9.6")
    assert version_key("9.6p1") < version_key("9.7")


@pytest.mark.parametrize(
    ("banner", "distro"),
    [
        ("SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.20", "ubuntu"),
        ("SSH-2.0-OpenSSH_9.2p1 Debian-2+deb12u3", "debian"),
        ("SSH-2.0-OpenSSH_8.0 Red Hat", "red hat"),
        ("SSH-2.0-OpenSSH_9.9", None),
        (None, None),
    ],
)
def test_service_banner_names_its_distribution(
    banner: str | None, distro: str | None
) -> None:
    assert banner_distro(banner) == distro
