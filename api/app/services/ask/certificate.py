"""The certificate a web asset presents and the DNS name it points at."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ask.source import Source, day
from shared.definitions.ask import CERT_EXPIRY_DAYS, MAX_CERT_NAMES, AskPart, FactTone
from shared.definitions.estate import provider_of
from shared.models.http_asset import HttpAsset
from shared.utils.datetime import utc_now
from shared.utils.infra import public_ca, shared_edge
from shared.utils.net import cert_covers
from shared.utils.text import counted

HTTPS_PORT = 443


@dataclass
class Presented:
    version: str | None
    subject_cn: str | None
    names: list[str]
    issuer: str | None
    issuer_org: str | None
    not_before: datetime | None
    not_after: datetime | None
    expired: bool | None
    self_signed: bool | None


async def load(
    session: AsyncSession, scan_id: uuid.UUID, name: str
) -> Presented | None:
    row = (
        await session.execute(
            select(
                HttpAsset.tls_version,
                HttpAsset.tls_subject_cn,
                HttpAsset.tls_sans,
                HttpAsset.tls_issuer_cn,
                HttpAsset.tls_issuer_org,
                HttpAsset.tls_not_before,
                HttpAsset.tls_not_after,
                HttpAsset.tls_expired,
                HttpAsset.tls_self_signed,
            )
            .where(
                HttpAsset.scan_id == scan_id,
                HttpAsset.host == name,
                HttpAsset.tls_fingerprint.isnot(None),
            )
            .order_by((HttpAsset.port == HTTPS_PORT).desc(), HttpAsset.port)
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    names = [str(n) for n in (row[2] or []) if n]
    return Presented(row[0], row[1], names, row[3], row[4], *row[5:])


def source(
    cert: Presented | None, *, name: str, cname: str | None, addresses: int
) -> Source | None:
    provider = (shared_edge(cname) or provider_of(cname)) if cname else None
    out = Source(
        AskPart.CERTIFICATE.value,
        "certificate_and_dns",
        label="certificate and DNS",
        recorded={
            "dns": {
                "cname": bool(cname),
                "cname_into": provider,
                "addresses": addresses,
            },
        },
    )
    out.write("cname", cname)
    if provider:
        out.fact(FactTone.FOR, f"CNAME into {provider}")
    if cert is None:
        return out if cname else None
    names_host = cert_covers(name, cert.subject_cn, cert.names)
    days = (cert.not_after - utc_now()).days if cert.not_after else None
    issuer = cert.issuer_org or cert.issuer
    out.recorded["certificate"] = {
        "tls_version": cert.version,
        "valid_from": cert.not_before,
        "valid_until": cert.not_after,
        "days_left": days,
        "expired": cert.expired,
        "self_signed": cert.self_signed,
        "names": len(cert.names),
        "wildcard": any(
            n.startswith("*.") for n in (cert.subject_cn or "", *cert.names)
        ),
        "names_this_host": names_host,
        "public_ca": public_ca(issuer),
    }
    out.write("certificate subject", cert.subject_cn)
    out.write("certificate issuer", issuer)
    out.write("certificate names", ", ".join(cert.names[:MAX_CERT_NAMES]))
    if not names_host and not cert.self_signed:
        out.fact(
            FactTone.AGAINST,
            "Certificate does not name this host",
            f"{counted(len(cert.names), 'name')} on the certificate",
        )
    if cert.expired or (days is not None and days < 0):
        out.fact(FactTone.AGAINST, "Certificate expired", day(cert.not_after) or None)
    elif days is not None and days <= CERT_EXPIRY_DAYS:
        out.fact(FactTone.AGAINST, f"Certificate expires in {counted(days, 'day')}")
    return out
