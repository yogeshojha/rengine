from __future__ import annotations

import pytest
import sqlalchemy as sa

from shared.definitions.software import PRODUCTS_BY_KEY
from shared.models.port import Port
from shared.models.software import NvdCpeMatch, NvdCve
from shared.services import software_match
from shared.services.nvd_corpus import _match_rows
from shared.utils.software import (
    VENDOR_BUILD,
    banner_distro,
    normalize_product,
    version_key,
)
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
    # a range ending at 9.8 excludes 9.8p1
    assert version_key("9.6p1") > version_key("9.6")
    assert version_key("9.6p1") < version_key("9.7")


@pytest.mark.parametrize(
    ("banner", "distro"),
    [
        ("SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.20", "ubuntu"),
        ("SSH-2.0-OpenSSH_9.2p1 Debian-2+deb12u3", "debian"),
        ("SSH-2.0-OpenSSH_8.0 Red Hat", "red hat"),
        ("SSH-2.0-OpenSSH_9.9p1", None),
        ("SSH-2.0-OpenSSH_9.9", VENDOR_BUILD),
        ("SSH-2.0-OpenSSH_7.4", VENDOR_BUILD),
        ("SSH-2.0-OpenSSH_7.9 FreeBSD-20200214", VENDOR_BUILD),
        ("SSH-2.0-OpenSSH_7.4p1 Raspbian-10+deb9u7", VENDOR_BUILD),
        ("SSH-2.0-dropbear_2024.85", None),
        (None, None),
    ],
)
def test_service_banner_names_its_distribution(
    banner: str | None, distro: str | None
) -> None:
    assert banner_distro(banner) == distro


PINNED = "CVE-2099-0101"
BEFORE = "CVE-2099-0102"
MATCH_COLUMNS = (
    "cve",
    "vendor",
    "product",
    "version_kind",
    "exact_key",
    "start_key",
    "start_incl",
    "end_key",
    "end_incl",
    "conditional",
)


def _openssh(version: str = "*", update: str = "*", **bounds: str) -> dict:
    criteria = f"cpe:2.3:a:openbsd:openssh:{version}:{update}:*:*:*:*:*:*"
    return {"criteria": criteria, "vulnerable": True, **bounds}


def _item(cve: str, *matches: dict) -> dict:
    return {"id": cve, "configurations": [{"nodes": [{"cpeMatch": list(matches)}]}]}


async def test_an_ssh_banner_reaches_the_match_on_its_portable_release(
    durable_estate, now
):
    estate = durable_estate
    s = estate.session
    for model in (NvdCpeMatch, NvdCve):
        await s.execute(sa.delete(model).where(model.cve.in_([PINNED, BEFORE])))
    items = [
        _item(PINNED, _openssh("9.3", "-"), _openssh("9.3", "p1")),
        _item(BEFORE, _openssh(versionEndExcluding="9.8")),
    ]
    for item in items:
        s.add(NvdCve(cve=item["id"], severity="high", cvss_score=8.1))
        for row in _match_rows(item):
            s.add(NvdCpeMatch(**dict(zip(MATCH_COLUMNS, row, strict=True))))
    scan = await estate.scan("t", "s1", at=now)
    target_id = await estate._target_of(scan)
    banners = {
        "198.51.100.1": "SSH-2.0-OpenSSH_9.3p1",
        "198.51.100.2": "SSH-2.0-OpenSSH_9.3p2",
        "198.51.100.3": "SSH-2.0-OpenSSH_9.8p1",
        "198.51.100.4": "SSH-2.0-OpenSSH_8.7",
    }
    for ip, banner in banners.items():
        found = identify(banner.encode() + b"\r\n", "ssh")
        s.add(
            Port(
                project_id=estate.project_id,
                scan_id=scan,
                target_id=target_id,
                ip=ip,
                number=22,
                service_name=found["service"],
                source="banner",
                product=found.get("product"),
                version=found.get("version"),
                banner=banner,
                discovered_at=now,
            )
        )
    await s.flush()

    def run(session):
        return software_match.match_scan(
            session, scan_id=scan, target_id=target_id, project_id=estate.project_id
        )

    await s.run_sync(run)
    rows = (
        await s.execute(
            sa.text(
                "SELECT ip, cve, caveats::text AS caveats FROM software_cves "
                "WHERE scan_id = :scan_id"
            ),
            {"scan_id": str(scan)},
        )
    ).all()
    assert {(r.ip, r.cve): r.caveats for r in rows} == {
        ("198.51.100.1", PINNED): "[]",
        ("198.51.100.1", BEFORE): "[]",
        ("198.51.100.2", BEFORE): "[]",
        ("198.51.100.4", BEFORE): '["backport"]',
    }
