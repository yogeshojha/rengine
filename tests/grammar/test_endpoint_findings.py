from __future__ import annotations

import pytest
from sqlalchemy import update

from app.services.endpoint import EndpointService
from shared.models.endpoint import EndpointFilter
from shared.models.vulnerability import Vulnerability

pytestmark = pytest.mark.grammar

LOG4SHELL = "CVE-2021-44228"
OTHER = "CVE-2019-0001"
YEAR = "CVE-2021"
ALL = {"high", "mixed", "low", "clean"}


async def _scan(estate, now):
    scan = await estate.scan("example.com", "run", at=now)
    for name in sorted(ALL):
        await estate.endpoints("run", ["/"], at=now, host=f"{name}.example.com")
    await estate.vulns("run", [("rce", "high")], at=now, host="high.example.com")
    await estate.vulns(
        "run", [("sqli", "high"), ("hsts", "low")], at=now, host="mixed.example.com"
    )
    await estate.vulns("run", [("banner", "low")], at=now, host="low.example.com")
    for cve, fingerprints in (
        (LOG4SHELL, ["rce", "sqli"]),
        (OTHER, ["hsts", "banner"]),
    ):
        await estate.session.execute(
            update(Vulnerability)
            .where(Vulnerability.fingerprint.in_(fingerprints))
            .values(cve_ids=[cve])
        )
    return scan


async def _hosts(estate, scan, q: str) -> set[str]:
    page = await EndpointService(estate.session).search(scan, EndpointFilter(q=q))
    assert page.error is None, q
    return {row.host.partition(".")[0] for row in page.items}


async def test_a_severity_matches_an_endpoint_with_one_such_finding(estate, now):
    scan = await _scan(estate, now)

    assert await _hosts(estate, scan, "vuln:high") == {"high", "mixed"}
    assert await _hosts(estate, scan, "vuln=high") == {"high", "mixed"}


async def test_not_equal_on_a_severity_leaves_out_every_endpoint_that_has_it(
    estate, now
):
    scan = await _scan(estate, now)

    assert await _hosts(estate, scan, "vuln!=high") == {"low", "clean"}
    assert await _hosts(estate, scan, "vuln!=[high,low]") == {"clean"}
    assert await _hosts(estate, scan, "vuln!=high") == await _hosts(
        estate, scan, "not vuln=high"
    )


async def test_not_equal_on_a_cve_leaves_out_every_endpoint_that_has_it(estate, now):
    scan = await _scan(estate, now)

    assert await _hosts(estate, scan, f"cve:{LOG4SHELL}") == {"high", "mixed"}
    assert await _hosts(estate, scan, f"cve!={LOG4SHELL}") == {"low", "clean"}
    assert await _hosts(estate, scan, f"cve!={LOG4SHELL}") == await _hosts(
        estate, scan, f"not cve:{LOG4SHELL}"
    )


async def test_a_regex_not_matching_a_cve_leaves_out_every_endpoint_that_has_it(
    estate, now
):
    scan = await _scan(estate, now)

    assert await _hosts(estate, scan, f"cve~{YEAR}") == {"high", "mixed"}
    assert await _hosts(estate, scan, f"cve!~{YEAR}") == {"low", "clean"}
    assert await _hosts(estate, scan, f"cve!~{YEAR}") == await _hosts(
        estate, scan, f"not cve~{YEAR}"
    )


@pytest.mark.parametrize(
    ("term", "negated"),
    [
        ("vuln=high", "vuln!=high"),
        (f"cve:{LOG4SHELL}", f"cve!={LOG4SHELL}"),
        (f"cve~{YEAR}", f"cve!~{YEAR}"),
    ],
)
async def test_a_finding_term_and_its_negative_form_split_the_endpoints(
    estate, now, term, negated
):
    scan = await _scan(estate, now)

    yes = await _hosts(estate, scan, term)
    no = await _hosts(estate, scan, negated)

    assert yes | no == ALL
    assert not yes & no
