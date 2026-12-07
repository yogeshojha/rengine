from __future__ import annotations

import pytest
from sqlalchemy import or_, select, update

from app.services.endpoint import EndpointService
from app.services.ip_address import IpAddressService
from app.services.port import PortService
from app.services.subdomain import SubdomainService
from app.services.vulnerability import VulnerabilityService
from shared.models.endpoint import EndpointFilter
from shared.models.http_asset import HttpAsset
from shared.models.ip_address import IpAddress
from shared.models.scan_correlation import IpGroupFilter, ServiceFilter
from shared.models.subdomain import Subdomain, SubdomainFilter
from shared.models.vulnerability import Vulnerability, VulnerabilityFilter
from shared.services.asset_query import QueryScope

pytestmark = pytest.mark.grammar

LOG4SHELL = "CVE-2021-44228"
OTHER_CVE = "CVE-2019-0001"
YEAR = "CVE-2021"
SERVED = "203.0.113.1"
PAGE = 0x0030242430D41010
UNLIKE = 0x7F3C1908A4D6E251
RENDER = f"{PAGE:016x}"

WITH = {"mixed", "match"}
WITHOUT = {"other", "bare", "spare"}

HIT = {
    "path": "/app",
    "words": 120,
    "lines": 12,
    "location": "https://login.example.com/",
    "content_hash": "aaa111",
    "header_hash": "bbb222",
    "jarm": "29d29d",
    "tracking_ids": ["UA-1234"],
    "response_body": "customer portal",
    "raw_response_header": "HTTP/1.1 200 OK\r\nServer: envoy\r\n",
    "response_headers": {"server": "envoy"},
    "tls_version": "tls13",
    "tls_subject_cn": "app.example.com",
    "tls_sans": ["app.example.com"],
    "tls_issuer": "Example CA",
    "tls_fingerprint": "ccc333",
    "ai_models": ["gpt-4"],
}
MISS = {
    "path": "/",
    "words": 5,
    "lines": 1,
    "location": "https://www.example.com/",
    "content_hash": "aaa111ff",
    "header_hash": "eee555",
    "jarm": "29d29dff",
    "tracking_ids": ["GTM-9999"],
    "response_body": "welcome page",
    "raw_response_header": "HTTP/1.1 200 OK\r\nServer: nginx\r\n",
    "response_headers": {"server": "nginx"},
    "tls_version": "tls12",
    "tls_subject_cn": "www.example.com",
    "tls_sans": ["www.example.com"],
    "tls_issuer": "Other CA",
    "tls_fingerprint": "fff666",
    "ai_models": [],
}

WEB_TERMS = [
    ("port:80", "port!=80"),
    ("service=http", "service!=http"),
    ("vuln=high", "vuln!=high"),
    (f"cve:{YEAR}", f"cve!={YEAR}"),
    (f"cve~{YEAR}", f"cve!~{YEAR}"),
    ("path=/app", "path!=/app"),
    ("path~^/app", "path!~^/app"),
    ("words:120", "words!=120"),
    ("lines:12", "lines!=12"),
    ("redirect=https://login.example.com/", "redirect!=https://login.example.com/"),
    ("redirect~login", "redirect!~login"),
    ("content_hash=aaa111", "content_hash!=aaa111"),
    ("tracking:UA-12", "tracking!=UA-12"),
    ("tracking~^UA-", "tracking!~^UA-"),
    ("body:portal", "body!=portal"),
    ("header:envoy", "header!=envoy"),
    ("header.server=envoy", "header.server!=envoy"),
    ("cert.cn=app.example.com", "cert.cn!=app.example.com"),
    ("cert.san:app.example", "cert.san!=app.example"),
    ('cert.issuer="Example CA"', 'cert.issuer!="Example CA"'),
    ("tls.version=tls13", "tls.version!=tls13"),
    ("jarm=29d29d", "jarm!=29d29d"),
    ("cert.fingerprint=ccc333", "cert.fingerprint!=ccc333"),
    ("header_hash=bbb222", "header_hash!=bbb222"),
    ("ai.model:gpt", "ai.model!=gpt"),
    ("ai.model:any", "ai.model!=any"),
]

SERVICE_TERMS = [
    (
        "host=app.example.com",
        "host!=app.example.com",
        {f"{SERVED}:443", f"{SERVED}:80"},
    ),
    ("host~^app", "host!~^app", {f"{SERVED}:443", f"{SERVED}:80"}),
    ("vuln=high", "vuln!=high", {f"{SERVED}:443"}),
    (f"cve:{YEAR}", f"cve!={YEAR}", {f"{SERVED}:443"}),
    (f"cve~{YEAR}", f"cve!~{YEAR}", {f"{SERVED}:443"}),
]
SERVICES = {f"{SERVED}:443", f"{SERVED}:80", "203.0.113.2:443", "203.0.113.9:25"}

ADDRESS_TERMS = [
    ("port:80", "port!=80"),
    ("service=http", "service!=http"),
    ("host=app.example.com", "host!=app.example.com"),
    ("host~^app", "host!~^app"),
    ("vuln=high", "vuln!=high"),
    (f"cve:{YEAR}", f"cve!={YEAR}"),
    (f"cve~{YEAR}", f"cve!~{YEAR}"),
]
ADDRESSES = {SERVED, "203.0.113.2", "203.0.113.4", "203.0.113.9"}

FINDING_TERMS = [
    ("status:200", "status!=200"),
    ("tech:ngin", "tech!=ngin"),
    ("asn:64500", "asn!=64500"),
    ("country=US", "country!=US"),
]
FINDINGS = {"on-app", "on-api", "no-asset"}

WORD_TERMS = [
    ("cdn:yes", "cdn!=yes", {"edge"}),
    ("cdn~yes", "cdn!~yes", {"edge"}),
    ("cdn:no", "cdn!=no", {"origin", "bare"}),
    ("waf:yes", "waf!=yes", {"edge"}),
    ("waf~yes", "waf!~yes", {"edge"}),
    ("waf:no", "waf!=no", {"origin", "bare"}),
    (f"screenshot:{RENDER}", f"screenshot!={RENDER}", {"edge"}),
    (f"screenshot~{RENDER}", f"screenshot!~{RENDER}", {"edge"}),
]
EDGES = {"edge", "origin", "bare"}


async def _name_cves(estate, named: dict[str, list[str]]) -> None:
    for cve, fingerprints in named.items():
        await estate.session.execute(
            update(Vulnerability)
            .where(Vulnerability.fingerprint.in_(fingerprints))
            .values(cve_ids=[cve])
        )


async def _web(estate, now):
    scan = await estate.scan("example.com", "run", at=now)
    await estate.hosts("run", ["mixed.example.com"], at=now, ips=["203.0.113.1"])
    await estate.hosts("run", ["match.example.com"], at=now, ips=["203.0.113.2"])
    await estate.hosts("run", ["other.example.com"], at=now, ips=["203.0.113.3"])
    await estate.hosts("run", ["bare.example.com", "spare.example.com"], at=now)
    await estate.ports(
        "run",
        [
            ("203.0.113.1", 80, "http"),
            ("203.0.113.1", 443, "https"),
            ("203.0.113.2", 80, "http"),
            ("203.0.113.3", 443, "https"),
        ],
        at=now,
    )
    await estate.vulns(
        "run", [("rce", "high"), ("hsts", "low")], at=now, host="mixed.example.com"
    )
    await estate.vulns("run", [("sqli", "high")], at=now, host="match.example.com")
    await estate.vulns("run", [("banner", "low")], at=now, host="other.example.com")
    await _name_cves(
        estate, {LOG4SHELL: ["rce", "sqli"], OTHER_CVE: ["hsts", "banner"]}
    )
    await estate.assets(
        "run", ["mixed.example.com", "match.example.com", "other.example.com"], at=now
    )
    await estate.assets("run", ["mixed.example.com"], at=now, port=8443)
    missed = or_(HttpAsset.host == "other.example.com", HttpAsset.port == 8443)
    await estate.session.execute(update(HttpAsset).where(missed).values(**MISS))
    await estate.session.execute(update(HttpAsset).where(~missed).values(**HIT))
    return scan


async def _network(estate, now):
    scan = await estate.scan("example.com", "run", at=now)
    await estate.hosts(
        "run", ["app.example.com", "www.example.com"], at=now, ips=[SERVED]
    )
    await estate.hosts("run", ["webapp.example.com"], at=now, ips=["203.0.113.2"])
    await estate.hosts("run", ["idle.example.com"], at=now, ips=["203.0.113.4"])
    await estate.ports(
        "run",
        [
            (SERVED, 443, "https"),
            (SERVED, 80, "http"),
            ("203.0.113.2", 443, "https"),
            ("203.0.113.9", 25, "smtp"),
        ],
        at=now,
    )
    await estate.vulns(
        "run",
        [("rce", "high"), ("hsts", "low")],
        at=now,
        host="app.example.com",
        port=443,
    )
    await estate.vulns(
        "run", [("banner", "low")], at=now, host="webapp.example.com", port=443
    )
    for ip, fingerprints in ((SERVED, ["rce", "hsts"]), ("203.0.113.2", ["banner"])):
        await estate.session.execute(
            update(Vulnerability)
            .where(Vulnerability.fingerprint.in_(fingerprints))
            .values(ip=ip)
        )
    await _name_cves(estate, {LOG4SHELL: ["rce"], OTHER_CVE: ["hsts", "banner"]})
    return scan


async def _findings(estate, now):
    scan = await estate.scan("example.com", "run", at=now)
    target = await estate.target("example.com")
    await estate.assets("run", ["app.example.com"], at=now, ip="203.0.113.1")
    await estate.assets(
        "run", ["app.example.com"], at=now, ip="203.0.113.1", port=8443, status=403
    )
    await estate.assets(
        "run", ["api.example.com"], at=now, ip="203.0.113.2", status=403
    )
    served = (HttpAsset.host == "app.example.com") & (HttpAsset.port == 443)
    await estate.session.execute(update(HttpAsset).where(served).values(tech=["nginx"]))
    await estate.session.execute(
        update(HttpAsset).where(~served).values(tech=["Apache"])
    )
    await estate.vulns("run", [("on-app", "high")], at=now, host="app.example.com")
    await estate.vulns("run", [("on-api", "low")], at=now, host="api.example.com")
    await estate.vulns("run", [("no-asset", "medium")], at=now, host="dns.example.com")
    for fingerprint, ip, response in (
        ("on-app", "203.0.113.1", served),
        ("on-api", "203.0.113.2", HttpAsset.host == "api.example.com"),
    ):
        asset = await estate.session.scalar(select(HttpAsset.id).where(response))
        await estate.session.execute(
            update(Vulnerability)
            .where(Vulnerability.fingerprint == fingerprint)
            .values(ip=ip, http_asset_id=asset)
        )
    for ip, asn, country in (
        ("203.0.113.1", 64500, "US"),
        ("203.0.113.2", 64501, "DE"),
    ):
        estate.session.add(
            IpAddress(
                project_id=estate.project_id,
                scan_id=scan,
                target_id=target,
                ip=ip,
                source="test",
                asn=asn,
                country=country,
                discovered_at=now,
            )
        )
    await estate.session.flush()
    return scan


async def _hosts(estate, scan, q: str) -> set[str]:
    page = await SubdomainService(estate.session).search(
        estate.project_id, scan, SubdomainFilter(q=q)
    )
    assert page.error is None, q
    return {row.name.partition(".")[0] for row in page.items}


async def _services(estate, scan, q: str) -> set[str]:
    page = await PortService(estate.session).search(scan, ServiceFilter(q=q))
    assert page.error is None, q
    return {f"{row.ip}:{row.port}" for row in page.items}


async def _addresses(estate, scope, q: str) -> set[str]:
    page = await IpAddressService(estate.session).search(scope, IpGroupFilter(q=q))
    assert page.error is None, q
    return {row.ip for row in page.items}


async def _fingerprints(estate, scan, q: str) -> set[str]:
    page = await VulnerabilityService(estate.session).search(
        scan, VulnerabilityFilter(q=q)
    )
    assert page.error is None, q
    return {row.fingerprint for row in page.items}


async def _paths(estate, scan, q: str) -> set[str]:
    page = await EndpointService(estate.session).search(scan, EndpointFilter(q=q))
    assert page.error is None, q
    return {row.path for row in page.items}


@pytest.mark.parametrize(("term", "negated"), WEB_TERMS)
async def test_a_negative_term_leaves_out_every_web_asset_that_has_the_value(
    estate, now, term, negated
):
    scan = await _web(estate, now)

    assert await _hosts(estate, scan, term) == WITH
    assert await _hosts(estate, scan, negated) == WITHOUT
    assert await _hosts(estate, scan, f"not {term}") == WITHOUT


async def test_negative_response_terms_join_with_or_and_not(estate, now):
    scan = await _web(estate, now)

    assert await _hosts(estate, scan, "tls.version!=tls13 or words!=120") == WITHOUT
    assert await _hosts(estate, scan, "path=/app or tls.version!=tls13") == (
        WITH | WITHOUT
    )
    assert await _hosts(estate, scan, "not tls.version!=tls13") == WITH
    assert await _hosts(estate, scan, "port:80 tls.version!=tls13") == set()


@pytest.mark.parametrize(("term", "negated", "matched"), WORD_TERMS)
async def test_a_negative_term_on_cdn_waf_or_screenshot_leaves_out_its_matches(
    estate, now, term, negated, matched
):
    scan = await estate.scan("example.com", "run", at=now)
    await estate.hosts(
        "run", ["edge.example.com"], at=now, cdn_name="cloudfront", phash=PAGE
    )
    await estate.hosts("run", ["origin.example.com"], at=now, phash=UNLIKE)
    await estate.hosts("run", ["bare.example.com"], at=now)
    await estate.session.execute(
        update(Subdomain)
        .where(Subdomain.name == "edge.example.com")
        .values(waf="cloudflare")
    )

    assert await _hosts(estate, scan, term) == matched
    assert await _hosts(estate, scan, negated) == EDGES - matched
    assert await _hosts(estate, scan, f"not {term}") == EDGES - matched


@pytest.mark.parametrize(("term", "negated", "matched"), SERVICE_TERMS)
async def test_a_negative_term_leaves_out_every_service_that_has_the_value(
    estate, now, term, negated, matched
):
    scan = await _network(estate, now)

    assert await _services(estate, scan, term) == matched
    assert await _services(estate, scan, negated) == SERVICES - matched
    assert await _services(estate, scan, f"not {term}") == SERVICES - matched


async def test_a_regex_not_matching_a_yes_word_leaves_out_every_service_with_a_model(
    estate, now
):
    scan = await _network(estate, now)
    await estate.assets("run", ["app.example.com"], at=now, ip=SERVED)
    await estate.session.execute(
        update(HttpAsset).values(ai_checked=True, ai_models=["gpt-4"])
    )
    named = {f"{SERVED}:443"}

    assert await _services(estate, scan, "ai.model~yes") == named
    assert await _services(estate, scan, "ai.model!~yes") == SERVICES - named
    assert await _services(estate, scan, "not ai.model~yes") == SERVICES - named


async def test_a_regex_not_matching_a_directory_leaves_out_its_branch(estate, now):
    scan = await estate.scan("example.com", "run", at=now)
    branch = {"/js/app.js", "/js/lib/dom.js"}
    rest = {"/css/site.css", "/"}
    await estate.endpoints("run", sorted(branch | rest), at=now)

    assert await _paths(estate, scan, "dir~/js") == branch
    assert await _paths(estate, scan, "dir!~/js") == rest
    assert await _paths(estate, scan, "not dir~/js") == rest


@pytest.mark.parametrize(("term", "negated"), ADDRESS_TERMS)
async def test_a_negative_term_leaves_out_every_address_that_has_the_value(
    estate, now, term, negated
):
    scan = await _network(estate, now)
    rest = ADDRESSES - {SERVED}

    assert await _addresses(estate, scan, term) == {SERVED}
    assert await _addresses(estate, scan, negated) == rest
    assert await _addresses(estate, scan, f"not {term}") == rest


async def test_a_term_and_its_negative_partition_services_and_addresses(estate, now):
    scan = await _network(estate, now)

    for term, negated, _ in SERVICE_TERMS:
        assert await _services(estate, scan, f"{term} or {negated}") == SERVICES
        assert await _services(estate, scan, f"{term} {negated}") == set()
    for term, negated in ADDRESS_TERMS:
        assert await _addresses(estate, scan, f"{term} or {negated}") == ADDRESSES
        assert await _addresses(estate, scan, f"{term} {negated}") == set()


@pytest.mark.parametrize(
    ("term", "negated"),
    [("target=example.com", "target!=example.com"), ("target~com$", "target!~com$")],
)
async def test_a_negative_target_leaves_out_an_address_two_targets_serve(
    estate, now, term, negated
):
    first = await estate.scan("example.com", "run", at=now)
    second = await estate.scan("example.com.au", "other", at=now)
    await estate.hosts("run", ["app.example.com"], at=now, ips=[SERVED])
    await estate.hosts("run", ["api.example.com"], at=now, ips=["203.0.113.2"])
    await estate.hosts("other", ["app.example.com.au"], at=now, ips=[SERVED])
    await estate.hosts("other", ["api.example.com.au"], at=now, ips=["203.0.113.3"])
    scope = QueryScope((first, second), project_id=estate.project_id)

    assert await _addresses(estate, scope, term) == {SERVED, "203.0.113.2"}
    assert await _addresses(estate, scope, negated) == {"203.0.113.3"}
    assert await _addresses(estate, scope, f"not {term}") == {"203.0.113.3"}


@pytest.mark.parametrize(("term", "negated"), FINDING_TERMS)
async def test_a_negative_term_leaves_out_every_finding_that_has_the_value(
    estate, now, term, negated
):
    scan = await _findings(estate, now)
    rest = FINDINGS - {"on-app"}

    assert await _fingerprints(estate, scan, term) == {"on-app"}
    assert await _fingerprints(estate, scan, negated) == rest
    assert await _fingerprints(estate, scan, f"not {term}") == rest


async def test_a_negative_term_counts_the_rows_it_opens(estate, now):
    scan = await _web(estate, now)
    hosts = SubdomainService(estate.session)
    queries = [negated for _, negated in WEB_TERMS]
    counted = await hosts.counts(estate.project_id, scan, queries)
    assert counted.computed
    for query in queries:
        assert counted.counts[query] == len(WITHOUT), query


async def test_a_negative_term_counts_the_services_and_addresses_it_opens(estate, now):
    scan = await _network(estate, now)
    services = {
        negated: len(SERVICES - matched) for _, negated, matched in SERVICE_TERMS
    }
    addresses = {negated: len(ADDRESSES) - 1 for _, negated in ADDRESS_TERMS}
    for service, make, expected in (
        (PortService(estate.session), ServiceFilter, services),
        (IpAddressService(estate.session), IpGroupFilter, addresses),
    ):
        counted = await service.counts(scan, list(expected), make())
        assert counted.computed
        for query, rows in expected.items():
            found = await service.search(scan, make(q=query, limit=1))
            assert found.error is None, query
            assert counted.counts[query] == found.total == rows, query


async def test_a_negative_term_counts_the_findings_it_opens(estate, now):
    scan = await _findings(estate, now)
    service = VulnerabilityService(estate.session)
    queries = [negated for _, negated in FINDING_TERMS]
    counted = await service.counts(scan, queries)
    assert counted.computed
    for query in queries:
        assert counted.counts[query] == len(FINDINGS) - 1, query
