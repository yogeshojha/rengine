from __future__ import annotations

import uuid

import pytest

from app.services.dashboard_overview import DashboardOverviewService
from app.services.target_estate import TargetEstateService, provider_of
from shared.definitions.estate import EstateReason, EstateTriageState
from shared.definitions.relations import TargetRelation
from shared.enums.dns import DnsRecordType
from shared.models.dns import DnsLookup, DnsRecord
from shared.models.http_asset import HttpAsset
from shared.models.infostealer import TargetInfostealer

pytestmark = pytest.mark.api


async def _asset(
    estate,
    scan: str,
    host: str,
    *,
    at,
    final_url: str | None = None,
    location: str | None = None,
    subject: str | None = None,
    sans: list[str] | None = None,
    ip: str | None = None,
    is_cdn: bool = False,
) -> None:
    sid = estate.scans[scan]
    estate.session.add(
        HttpAsset(
            project_id=estate.project_id,
            scan_id=sid,
            target_id=await estate._target_of(sid),
            url=f"https://{host}",
            host=host,
            port=443,
            status_code=200,
            final_url=final_url,
            location=location,
            ip=ip,
            is_cdn=is_cdn,
            tls_fingerprint=uuid.uuid4().hex if sans or subject else None,
            tls_subject_cn=subject,
            tls_sans=sans or [],
            discovered_at=at,
        )
    )
    await estate.session.flush()


async def _dns(estate, value: str, records: list[tuple[str, str]], at) -> None:
    tid = estate.targets[value]
    lookup = DnsLookup(target_id=tid, host=value, queried_at=at)
    estate.session.add(lookup)
    await estate.session.flush()
    for kind, record in records:
        estate.session.add(
            DnsRecord(
                dns_lookup_id=lookup.id,
                target_id=tid,
                record_type=DnsRecordType(kind),
                value=record,
            )
        )
    await estate.session.flush()


async def _estate(estate, value: str, scan: str):
    return await TargetEstateService(estate.session).for_target(
        estate.project_id, estate.targets[value], estate.scans[scan]
    )


async def _services(estate, value: str, services: list[tuple[str, int]]) -> None:
    estate.session.add(
        TargetInfostealer(
            target_id=estate.targets[value],
            domain=value,
            services=[{"name": name, "count": count} for name, count in services],
        )
    )
    await estate.session.flush()


def _signals(out, domain: str) -> list[str]:
    row = next((d for d in out.domains if d.domain == domain), None)
    return [s.kind for s in row.signals] if row else []


async def test_a_redirect_into_another_domain_is_a_relative(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await _asset(
        estate,
        "a",
        "www.financialombudsman.gov.cy",
        at=now,
        final_url="https://financialombudsman.org.cy/",
    )
    await _asset(estate, "a", "apply.gov.cy", at=now, location="https://1.2.3.4/")

    out = await _estate(estate, "gov.cy", "a")

    assert _signals(out, "financialombudsman.org.cy") == [EstateReason.REDIRECT.value]
    assert out.counts.untracked == 1
    assert all(d.domain != "1.2.3.4" for d in out.domains)


async def test_a_cname_into_a_platform_is_a_provider_not_a_relative(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await estate.hosts("a", ["www.gov.cy"], at=now, cname="portal-prod.a03.azurefd.net")
    await estate.hosts("a", ["eas.capo.gov.cy"], at=now, cname="eas.x.hdsec.xyz")

    out = await _estate(estate, "gov.cy", "a")

    assert _signals(out, "hdsec.xyz") == [EstateReason.CNAME.value]
    assert [(p.name, p.kind) for p in out.providers] == [("Azure Front Door", "edge")]
    assert out.providers[0].query == "cname:azurefd.net"


async def test_a_certificate_for_another_organisation_is_direct_evidence(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await _asset(
        estate,
        "a",
        "eforms.moec.gov.cy",
        at=now,
        subject="*.schools.ac.cy",
        sans=["*.schools.ac.cy", "schools.ac.cy"],
    )

    out = await _estate(estate, "gov.cy", "a")

    assert _signals(out, "schools.ac.cy") == [EstateReason.CERT_SUBJECT.value]
    assert out.neighbours == []


async def test_a_platform_certificate_makes_neighbours_not_relatives(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    tenants = [f"tenant{i}.example{i}.com" for i in range(8)]
    await _asset(
        estate,
        "a",
        "helpdesk.gov.cy",
        at=now,
        subject="servicedesk.vendor.ie",
        sans=[*tenants, "helpdesk.gov.cy"],
    )

    out = await _estate(estate, "gov.cy", "a")

    assert out.domains == []
    assert [n.subject for n in out.neighbours] == ["servicedesk.vendor.ie"]
    assert out.neighbours[0].names == 8


async def test_a_name_on_the_targets_own_certificate_is_a_relative(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await _asset(
        estate,
        "a",
        "cyprus-tomorrow.gov.cy",
        at=now,
        subject="cyprus-tomorrow.gov.cy",
        sans=["cyprus-tomorrow.gov.cy", "childcom.org.cy"],
    )

    out = await _estate(estate, "gov.cy", "a")

    assert _signals(out, "childcom.org.cy") == [EstateReason.CERT_SAN.value]


async def test_a_tracked_domain_is_marked_and_ranked_after_candidates(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await estate.scan("childcom.org.cy", "b", at=now)
    await _asset(
        estate,
        "a",
        "www.gov.cy",
        at=now,
        final_url="https://childcom.org.cy/",
    )
    await _asset(estate, "a", "x.gov.cy", at=now, final_url="https://other.cy/")

    out = await _estate(estate, "gov.cy", "a")

    tracked = next(d for d in out.domains if d.domain == "childcom.org.cy")
    assert tracked.target_id == estate.targets["childcom.org.cy"]
    assert [d.domain for d in out.domains] == ["other.cy", "childcom.org.cy"]
    assert sum(1 for d in out.domains if d.target_id is not None) == 1


async def test_dns_records_name_providers_and_skip_own_infrastructure(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await _dns(
        estate,
        "gov.cy",
        [
            ("NS", "ns01.gov.cy"),
            ("NS", "dns41.cloudns.net"),
            ("MX", "mail03.gov.cy"),
            (
                "TXT",
                "v=spf1 ip4:212.31.118.0/24 include:spf.protection.outlook.com -all",
            ),
        ],
        now,
    )

    out = await _estate(estate, "gov.cy", "a")

    assert {(p.name, p.kind) for p in out.providers} == {
        ("ClouDNS", "dns"),
        ("Microsoft 365", "mail"),
    }


async def test_the_project_estate_merges_candidates_across_targets(estate, now):
    await estate.scan("one.cy", "a", at=now)
    await estate.scan("two.cy", "b", at=now)
    await estate.hosts("a", ["www.one.cy"], at=now)
    await estate.hosts("b", ["www.two.cy", "x.two.cy"], at=now)
    await _asset(estate, "a", "www.one.cy", at=now, final_url="https://shared.cy/")
    await _asset(estate, "b", "www.two.cy", at=now, final_url="https://shared.cy/")
    await _asset(estate, "b", "x.two.cy", at=now, final_url="https://only.cy/")

    out = await TargetEstateService(estate.session).for_project(estate.project_id)

    dashboard = await DashboardOverviewService(estate.session).discovery(
        estate.project_id
    )
    assert dashboard.domains[0].domain == "shared.cy"
    assert [s.observed_at for s in dashboard.domains[0].sources] == [now, now]
    assert out.targets_examined == 2
    assert [d.domain for d in out.domains] == ["shared.cy", "only.cy"]
    assert sorted(s.target_value for s in out.domains[0].sources) == [
        "one.cy",
        "two.cy",
    ]


def test_provider_names_come_from_the_suffix_map():
    assert provider_of("dsf-prod.a03.azurefd.net") == "Azure Front Door"
    assert provider_of("j.sni.global.fastly.net") == "Fastly"
    assert provider_of("leela.connectit.gr") is None


async def test_names_under_a_registry_target_are_its_own(estate, now):
    await estate.scan("go.id", "a", at=now)
    await _asset(
        estate, "a", "www.go.id", at=now, final_url="https://kemenperin.go.id/"
    )
    await _asset(estate, "a", "x.go.id", at=now, final_url="https://pemdes.desa.id/")

    out = await _estate(estate, "go.id", "a")

    assert [d.domain for d in out.domains] == ["pemdes.desa.id"]


async def test_infostealer_services_are_candidates_without_providers_or_noise(
    estate, now
):
    await estate.scan("tigo.com.co", "a", at=now)
    await _services(
        estate,
        "tigo.com.co",
        [
            ("udemy.com", 63),
            ("microsoftonline.com", 84),
            ("force.com", 17),
            ("200.13.250.190", 11),
            ("10.158.122.58", 2),
            ("com.google.android.gm", 7),
            ("com.microsoft.office.lync15", 11),
            ("tigo.com.co", 40),
            ("intranet.corp", 3),
        ],
    )

    out = await _estate(estate, "tigo.com.co", "a")

    assert [d.domain for d in out.domains] == ["udemy.com"]
    row = out.domains[0]
    assert row.strength == 0
    assert [(s.kind, s.detail) for s in row.signals] == [
        (EstateReason.EMPLOYEE_LOGINS.value, "63 credentials")
    ]
    assert out.counts.untracked == 1


async def test_a_brand_or_nameserver_tie_makes_an_infostealer_service_direct(
    estate, now
):
    await estate.scan("tigo.com.co", "a", at=now)
    await _dns(
        estate,
        "tigo.com.co",
        [("NS", "nsbog01.une.net.co"), ("NS", "lauta.une.net.co")],
        now,
    )
    await _services(
        estate,
        "tigo.com.co",
        [("tigoune.com", 603), ("une.net.co", 200), ("gointegro.com", 41)],
    )

    out = await _estate(estate, "tigo.com.co", "a")

    by = {d.domain: d for d in out.domains}
    assert [d.domain for d in out.domains][:2] == ["tigoune.com", "une.net.co"]
    assert by["tigoune.com"].strength == 1
    assert _signals(out, "tigoune.com") == [
        EstateReason.EMPLOYEE_LOGINS.value,
        EstateReason.NAME.value,
    ]
    assert by["une.net.co"].strength == 1
    assert _signals(out, "une.net.co") == [
        TargetRelation.NAMESERVER.value,
        EstateReason.EMPLOYEE_LOGINS.value,
    ]
    assert by["gointegro.com"].strength == 0


async def test_a_short_brand_ties_nothing(estate, now):
    await estate.scan("une.com.co", "a", at=now)
    await _services(estate, "une.com.co", [("fortune.com", 5)])

    out = await _estate(estate, "une.com.co", "a")

    assert out.domains[0].strength == 0


async def test_infostealer_candidates_rank_by_credentials(estate, now):
    await estate.scan("tigo.com.co", "a", at=now)
    await _services(
        estate,
        "tigo.com.co",
        [("acsendo.com", 6), ("emtelco.co", 32), ("webex.com", 3)],
    )

    out = await _estate(estate, "tigo.com.co", "a")

    assert [d.domain for d in out.domains] == ["emtelco.co", "acsendo.com", "webex.com"]
    assert out.domains[0].signals[0].count == 32


async def _cached(estate, value: str, scan: str):
    return await TargetEstateService(estate.session).cached_for_target(
        estate.project_id, estate.targets[value], estate.scans[scan]
    )


async def test_the_target_page_estate_is_built_once_per_revision(
    estate, now, monkeypatch
):
    await estate.scan("gov.cy", "a", at=now)
    await _asset(estate, "a", "x.gov.cy", at=now, final_url="https://other.cy/")
    built = 0
    original = TargetEstateService.for_target

    async def _counted(self, *args, **kwargs):
        nonlocal built
        built += 1
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(TargetEstateService, "for_target", _counted)

    first = await _cached(estate, "gov.cy", "a")
    second = await _cached(estate, "gov.cy", "a")

    assert [d.domain for d in first.domains] == ["other.cy"]
    assert second == first
    assert built == 1


async def test_triage_reaches_the_cached_target_estate(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await _asset(estate, "a", "x.gov.cy", at=now, final_url="https://other.cy/")
    before = await _cached(estate, "gov.cy", "a")

    await TargetEstateService(estate.session).triage(
        estate.project_id, ["other.cy"], EstateTriageState.DISMISSED.value
    )
    after = await _cached(estate, "gov.cy", "a")

    assert (before.counts.untracked, after.counts.untracked) == (1, 0)
    assert after.domains[0].state == EstateTriageState.DISMISSED.value


async def test_a_new_target_reaches_the_cached_target_estate(estate, now):
    await estate.scan("gov.cy", "a", at=now)
    await _asset(estate, "a", "x.gov.cy", at=now, final_url="https://other.cy/")
    before = await _cached(estate, "gov.cy", "a")

    await estate.scan("other.cy", "b", at=now)
    after = await _cached(estate, "gov.cy", "a")

    assert before.domains[0].target_id is None
    assert after.domains[0].target_id == estate.targets["other.cy"]
