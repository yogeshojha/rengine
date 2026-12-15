import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import BigInteger, Column, Index, Text
from sqlmodel import Field, SQLModel, UniqueConstraint

from shared.definitions.asset_query import MAX_QUERY_LENGTH
from shared.definitions.endpoints import MAX_HOST_LENGTH, MAX_URL_LENGTH
from shared.definitions.evidence import Evidence
from shared.definitions.software import (
    MAX_CHECK_ID,
    MAX_CPE,
    MAX_NAME,
    MAX_PRODUCT,
    MAX_VENDOR,
    MAX_VERSION,
    Confidence,
    RangeSource,
    VersionSource,
)
from shared.definitions.surface import MAX_SELECTED_ROWS
from shared.definitions.vulnerabilities import Severity
from shared.models.asset_query import QueryError
from shared.models.fields import json_list
from shared.utils.datetime import utc_now


class NvdCve(SQLModel, table=True):
    """One published CVE, as NVD states it."""

    __tablename__ = "nvd_cves"

    cve: str = Field(max_length=30, primary_key=True)
    severity: str | None = Field(default=None, max_length=16)
    cvss_score: float | None = Field(default=None)
    cvss_vector: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, sa_column=Column(Text))
    published_at: datetime | None = Field(default=None)
    last_modified_at: datetime | None = Field(default=None)


class NvdCpeMatch(SQLModel, table=True):
    """One version range NVD states a CVE applies to."""

    __tablename__ = "nvd_cpe_matches"

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    cve: str = Field(max_length=30, index=True)
    vendor: str = Field(max_length=MAX_VENDOR)
    product: str = Field(max_length=MAX_PRODUCT)
    version_kind: str = Field(max_length=1)
    exact_key: str | None = Field(default=None, max_length=160)
    start_key: str | None = Field(default=None, max_length=160)
    start_incl: bool = Field(default=False)
    end_key: str | None = Field(default=None, max_length=160)
    end_incl: bool = Field(default=False)
    conditional: bool = Field(default=False)


class CveRecord(SQLModel, table=True):
    """One published CVE as its publisher states it, for the products the match knows."""

    __tablename__ = "cve_records"

    cve: str = Field(max_length=30, primary_key=True)
    severity: str | None = Field(default=None, max_length=16)
    cvss_score: float | None = Field(default=None)
    cvss_vector: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, sa_column=Column(Text))
    published_at: datetime | None = Field(default=None)


class CveRecordRange(SQLModel, table=True):
    """One version range a CVE's publisher states, filed under the NVD pair."""

    __tablename__ = "cve_record_ranges"

    id: int | None = Field(
        default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True)
    )
    cve: str = Field(max_length=30, index=True)
    vendor: str = Field(max_length=MAX_VENDOR)
    product: str = Field(max_length=MAX_PRODUCT)
    version_kind: str = Field(max_length=1)
    exact_key: str | None = Field(default=None, max_length=160)
    start_key: str | None = Field(default=None, max_length=160)
    start_incl: bool = Field(default=False)
    end_key: str | None = Field(default=None, max_length=160)
    end_incl: bool = Field(default=False)
    conditional: bool = Field(default=False)


class SoftwareCve(SQLModel, table=True):
    """A CVE inferred from the version an asset reports."""

    __tablename__ = "software_cves"
    __table_args__ = (
        UniqueConstraint("scan_id", "fingerprint", name="uq_software_scan_fingerprint"),
        Index("ix_software_cves_scan_host", "scan_id", "host"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    scan_id: uuid.UUID = Field(foreign_key="scans.id", index=True, ondelete="CASCADE")
    target_id: uuid.UUID = Field(foreign_key="targets.id", ondelete="CASCADE")
    project_id: uuid.UUID = Field(foreign_key="projects.id", index=True)

    fingerprint: str = Field(max_length=64, index=True)
    cve: str = Field(max_length=30, index=True)

    # what it runs
    name: str = Field(max_length=MAX_NAME)
    version: str = Field(max_length=MAX_VERSION)
    vendor: str = Field(max_length=MAX_VENDOR)
    product: str = Field(max_length=MAX_PRODUCT)
    cpe: str = Field(max_length=MAX_CPE)
    version_source: str = Field(default=VersionSource.BANNER.value, max_length=16)
    version_check: str | None = Field(default=None, max_length=MAX_CHECK_ID)
    range_source: str = Field(default=RangeSource.NVD.value, max_length=16)

    # what it is worth
    severity: str = Field(default=Severity.UNKNOWN.value, max_length=16)
    cvss_score: float | None = Field(default=None)
    epss_score: float | None = Field(default=None)
    epss_percentile: float | None = Field(default=None)
    is_kev: bool = Field(default=False, index=True)
    kev_ransomware: bool = Field(default=False)
    kev_due_date: date | None = Field(default=None)
    exploit_score: int = Field(default=0, index=True)
    intel_kinds: list = json_list()
    confidence: str = Field(default=Confidence.HIGH.value, max_length=16)
    caveats: list = json_list()
    evidence: str = Field(default=Evidence.INFERRED.value, max_length=16)
    fixed_in: str | None = Field(default=None, max_length=MAX_VERSION)
    fixed_in_assets: int | None = Field(default=None)

    # where it is
    host: str | None = Field(default=None, max_length=MAX_HOST_LENGTH)
    ip: str | None = Field(default=None, max_length=45, index=True)
    port: int | None = Field(default=None)
    url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    http_asset_id: uuid.UUID | None = Field(default=None)
    port_id: uuid.UUID | None = Field(default=None)

    discovered_at: datetime = Field(default_factory=utc_now, index=True)
    created_at: datetime = Field(default_factory=utc_now)


# ---------- read models ----------


class SoftwareCveRead(BaseModel):
    id: uuid.UUID
    scan_id: uuid.UUID
    target_id: uuid.UUID
    fingerprint: str = ""
    target_value: str | None = None
    cve: str
    name: str
    version: str
    vendor: str
    product: str
    cpe: str
    version_source: str
    version_source_label: str
    version_check: str | None = None
    range_source: str
    range_source_label: str
    severity: str
    cvss_score: float | None = None
    epss_score: float | None = None
    epss_percentile: float | None = None
    band: str | None = None
    is_kev: bool = False
    kev_ransomware: bool = False
    kev_due_date: date | None = None
    exploit_score: int = 0
    intel_kinds: list[str] = []
    confidence: str
    confidence_label: str
    caveats: list[dict] = []
    evidence: str = Evidence.INFERRED.value
    evidence_label: str = ""
    fixed_in: str | None = None
    fixed_in_assets: int | None = None
    description: str | None = None
    host: str | None = None
    ip: str | None = None
    port: int | None = None
    url: str | None = None
    http_asset_id: uuid.UUID | None = None
    port_id: uuid.UUID | None = None
    discovered_at: datetime
    is_new: bool = False


class SoftwareCoverage(BaseModel):
    """What the inference reached, and what it could not."""

    components: int = 0
    mapped: int = 0
    unmapped: int = 0
    matched: int = 0
    findings: int = 0
    capped_at: int | None = None
    feed_ready: bool = False
    feed_age_hours: float | None = None
    stale: bool = False


class SoftwareFacet(BaseModel):
    key: str
    label: str
    count: int = 0


class SoftwareFacets(BaseModel):
    severity: list[SoftwareFacet] = []
    confidence: list[SoftwareFacet] = []
    source: list[SoftwareFacet] = []
    caveat: list[SoftwareFacet] = []
    evidence: list[SoftwareFacet] = []
    range: list[SoftwareFacet] = []
    product: list[SoftwareFacet] = []


class SoftwarePage(BaseModel):
    items: list[SoftwareCveRead] = []
    total: int = 0
    total_capped: bool = False
    error: QueryError | None = None


class SoftwareFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str | None = Field(default=None, max_length=MAX_QUERY_LENGTH)
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_SELECTED_ROWS)
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=100_000_000)
    sort: str | None = Field(default=None, max_length=20)
    direction: str | None = Field(default=None, max_length=4)
