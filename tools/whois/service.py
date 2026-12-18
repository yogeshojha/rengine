"""WHOIS lookups, standalone or persisted per target."""

import asyncio
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, delete, exists, select, text, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from shared.definitions.domains import public_suffix, registrable_domain
from shared.enums.target import HOSTNAME_TARGET_TYPES, TargetType
from shared.enums.whois import WhoisLookupType
from shared.logging import get_logger
from shared.models.target import Target
from shared.models.whois import WhoisNameserver, WhoisRecord
from shared.services import locks
from shared.services.project_access import ProjectSet, project_clause
from shared.utils.datetime import normalize_datetime, utc_now
from shared.utils.net import is_registry_routable
from shared.utils.privacy import (
    registrant_key,
    registrant_key_sql,
)
from shared.utils.validation import (
    extract_asn_number,
    normalize_domain,
    normalize_query,
    validate_ip,
    validate_target,
)
from tools.whois.models import (
    WhoisASNResponse,
    WhoisDomainResponse,
    WhoisIPResponse,
    WhoisResponse,
)
from tools.whois.parser import (
    parse_asn_response,
    parse_domain_response,
    parse_ip_response,
)
from tools.whois.providers import port43
from tools.whois.providers.whoisit import (
    RDAPProvider,
    RDAPProviderError,
    RDAPUnsupportedError,
)

logger = get_logger(__name__)

WHOIS_LOCK_NAMESPACE = 0x5748

DEFAULT_CACHE_TTL_DAYS = 7
BOOTSTRAP_MAX_AGE_DAYS = 3

# cap rows per correlation group
MAX_CORRELATION_RECORDS = 500

_REGISTRANT_KEY_SQL = registrant_key_sql(WhoisRecord.registrant_name)


def record_visible(access: ProjectSet) -> ColumnElement[bool]:
    """Every record for an administrator, else one a target of an open project holds."""
    if access is None:
        return true()
    return exists(
        select(Target.id).where(
            Target.whois_record_id == WhoisRecord.id,
            project_clause(access, Target.project_id),
        )
    )


_CAPPED = {
    column.name: column.type.length
    for column in WhoisRecord.__table__.columns
    if getattr(column.type, "length", None) and column.name != "query_value"
}
_NAMESERVER_WIDTH = WhoisNameserver.__table__.c.nameserver.type.length


@dataclass(slots=True)
class WhoisLookupResult:
    """Result of an async WHOIS lookup, including cache provenance."""

    response: "WhoisResponse"
    cache_hit: bool


class WhoisError(Exception):
    """Base exception for whois service errors."""


class WhoisValidationError(WhoisError):
    """Raised when input validation fails."""


class WhoisLookupError(WhoisError):
    """Raised when a WHOIS lookup fails."""


class WhoisNotApplicableError(WhoisError):
    """Raised when no registry holds a record for the query."""


class WhoisService:
    """WHOIS lookup service with optional DB caching."""

    def __init__(
        self,
        cache_ttl_days: int = DEFAULT_CACHE_TTL_DAYS,
        proxy_url: str | None = None,
    ) -> None:
        self._provider = RDAPProvider(proxy_url=proxy_url)
        self._proxy_url = proxy_url
        self.cache_ttl_days = cache_ttl_days

    # Core lookup (sync, no DB)

    def do_lookup(self, query: str, target_type) -> WhoisResponse:
        match target_type:
            case TargetType.DOMAIN:
                return self.lookup_domain(query)
            case TargetType.IP | TargetType.IP_RANGE:
                return self.lookup_ip(query)
            case TargetType.ASN:
                asn_number = extract_asn_number(query)
                return self.lookup_asn(asn_number, query)
            case TargetType.URL:
                bare = query.strip()
                host = bare if validate_ip(bare) else normalize_domain(query)
                return (
                    self.lookup_ip(host)
                    if validate_ip(host)
                    else self.lookup_domain(host)
                )
            case _:
                msg = f"Unsupported target type for WHOIS: {target_type}"
                raise WhoisValidationError(msg)

    def _fresh_lookup(self, query: str, target_type) -> WhoisResponse:
        self.ensure_ready()
        return self.do_lookup(query, target_type)

    @staticmethod
    def lookup_key(query: str, target_type) -> str:
        """The value a registry is asked for, also the cache and record key."""
        normalized = normalize_query(query, target_type)
        if target_type in HOSTNAME_TARGET_TYPES:
            return registrable_domain(normalized) or normalized
        return normalized

    def lookup_domain(self, domain: str) -> WhoisResponse:
        host = normalize_domain(domain)
        domain = registrable_domain(host) or host
        try:
            raw = self._provider.lookup_domain(domain)
            return parse_domain_response(raw, domain)
        except RDAPUnsupportedError:
            return self._lookup_domain_port43(domain)
        except RDAPProviderError as e:
            raise WhoisLookupError(str(e)) from e

    def _lookup_domain_port43(self, domain: str) -> WhoisResponse:
        """Ask the registry's port-43 server."""
        try:
            raw = port43.lookup_domain(domain, proxy_url=self._proxy_url)
        except port43.Port43Error as e:
            suffix = public_suffix(domain) or domain.rsplit(".", 1)[-1]
            msg = f"No RDAP server for .{suffix}. {e}"
            raise WhoisLookupError(msg) from e
        return parse_domain_response(raw, domain)

    def lookup_ip(self, ip: str) -> WhoisResponse:
        ip = ip.strip()
        if not is_registry_routable(ip):
            msg = f"{ip} is outside publicly routable address space."
            raise WhoisNotApplicableError(msg)
        try:
            raw = self._provider.lookup_ip(ip)
            return parse_ip_response(raw, ip)
        except RDAPProviderError as e:
            raise WhoisLookupError(str(e)) from e

    def lookup_asn(self, asn: int, original_query: str = "") -> WhoisResponse:
        query_str = original_query or str(asn)
        try:
            raw = self._provider.lookup_asn(asn)
            return parse_asn_response(raw, query_str)
        except RDAPProviderError as e:
            raise WhoisLookupError(str(e)) from e

    # Async DB operations (API context)
    async def lookup(
        self,
        query: str,
        target_type=None,
        store_in_db: bool = True,
        session: AsyncSession | None = None,
        *,
        cache_where: ColumnElement[bool] | None = None,
    ) -> WhoisLookupResult:
        """Async WHOIS lookup with optional DB caching."""
        if not query or not query.strip():
            msg = "Query cannot be empty"
            raise WhoisValidationError(msg)

        query = query.strip()

        if target_type is None:
            target_type = self._detect_type(query)

        normalized = self.lookup_key(query, target_type)

        if store_in_db and session:
            cached = await self._get_cached_record(session, normalized, cache_where)
            if cached and self._is_cache_fresh(cached):
                logger.debug(f"WHOIS cache hit for {normalized}")
                return WhoisLookupResult(
                    response=self._reconstruct_response(cached),
                    cache_hit=True,
                )

        response = await asyncio.to_thread(self._fresh_lookup, normalized, target_type)

        if store_in_db and session:
            await self._store_record(session, response, normalized, cache_where)

        return WhoisLookupResult(response=response, cache_hit=False)

    async def _get_cached_record(
        self,
        session: AsyncSession,
        query_value: str,
        where: ColumnElement[bool] | None = None,
    ) -> WhoisRecord | None:
        result = await session.execute(
            select(WhoisRecord).where(
                WhoisRecord.query_value == query_value,
                true() if where is None else where,
            )
        )
        return result.scalar_one_or_none()

    async def _held_elsewhere(
        self,
        session: AsyncSession,
        record: WhoisRecord | None,
        where: ColumnElement[bool] | None,
    ) -> bool:
        if record is None or where is None:
            return False
        held = await session.scalar(
            select(WhoisRecord.id).where(WhoisRecord.id == record.id, where)
        )
        return held is None

    async def _store_record(
        self,
        session: AsyncSession,
        response: WhoisResponse,
        query_value: str,
        where: ColumnElement[bool] | None = None,
    ) -> WhoisRecord | None:
        """Store or update a WHOIS record that `where` admits."""
        existing = await self._get_cached_record(session, query_value)
        if await self._held_elsewhere(session, existing, where):
            return None
        db_fields = self._prepare_db_fields(response)
        now = utc_now()

        if existing:
            for key, value in db_fields.items():
                setattr(existing, key, value)
            existing.queried_at = now
            existing.updated_at = now
            await session.flush()
            await self._sync_nameservers(
                session, existing.id, db_fields.get("nameservers")
            )
            await session.commit()
            return existing

        record = WhoisRecord(**db_fields, queried_at=now)
        session.add(record)
        try:
            await session.flush()
            await self._sync_nameservers(
                session, record.id, db_fields.get("nameservers")
            )
            await session.commit()
            return record
        except IntegrityError:
            await session.rollback()
            existing = await self._get_cached_record(session, query_value)
            if existing is None:
                raise
            if await self._held_elsewhere(session, existing, where):
                return None
            for key, value in db_fields.items():
                setattr(existing, key, value)
            existing.queried_at = now
            existing.updated_at = now
            await session.flush()
            await self._sync_nameservers(
                session, existing.id, db_fields.get("nameservers")
            )
            await session.commit()
            return existing

    # Sync DB operations (Celery worker context)

    def get_cached_record_sync(
        self, session: Session, query_value: str
    ) -> WhoisRecord | None:
        """Get cached WHOIS record (sync)."""
        result = session.execute(
            select(WhoisRecord).where(WhoisRecord.query_value == query_value)
        )
        return result.scalar_one_or_none()

    def store_record_sync(
        self, session: Session, response: WhoisResponse
    ) -> WhoisRecord:
        """Store or update a WHOIS record (sync)."""
        db_fields = self._prepare_db_fields(response)
        now = utc_now()

        existing = self.get_cached_record_sync(session, db_fields["query_value"])

        if existing:
            for key, value in db_fields.items():
                setattr(existing, key, value)
            existing.queried_at = now
            existing.updated_at = now
            session.flush()
            self._sync_nameservers_sync(
                session, existing.id, db_fields.get("nameservers")
            )
            session.commit()
            return existing

        record = WhoisRecord(**db_fields, queried_at=now)
        try:
            with session.begin_nested():
                session.add(record)
                session.flush()
        except IntegrityError:
            winner = self.get_cached_record_sync(session, db_fields["query_value"])
            if winner is None:
                raise
            session.commit()
            return winner
        self._sync_nameservers_sync(session, record.id, db_fields.get("nameservers"))
        session.commit()
        session.refresh(record)
        return record

    def get_or_create_record_sync(
        self,
        session: Session,
        normalized_query: str,
        target_type,
        *,
        force: bool = False,
        projects: Collection[uuid.UUID],
    ) -> WhoisRecord:
        """Get cached record or perform lookup and store (sync)."""
        existing = self.get_cached_record_sync(session, normalized_query)
        if not force and self._reusable_sync(session, existing, projects):
            return existing

        with locks.unbounded(session):
            session.execute(
                text("SELECT pg_advisory_xact_lock(:ns, hashtext(:q))"),
                {"ns": WHOIS_LOCK_NAMESPACE, "q": normalized_query},
            )
        existing = self.get_cached_record_sync(session, normalized_query)
        if not force and self._reusable_sync(session, existing, projects):
            return existing

        response = self.do_lookup(normalized_query, target_type)
        return self.store_record_sync(session, response)

    # Shared helpers

    def _prepare_db_fields(self, response: WhoisResponse) -> dict:
        """Prepare response fields for DB storage."""
        db_fields = response.to_db_fields()
        for key, value in db_fields.items():
            if isinstance(value, datetime):
                db_fields[key] = normalize_datetime(value)
            elif (
                key in _CAPPED and isinstance(value, str) and len(value) > _CAPPED[key]
            ):
                logger.warning("whois value over its column width dropped", field=key)
                db_fields[key] = ""
        if db_fields.get("nameservers"):
            db_fields["nameservers"] = [
                ns for ns in db_fields["nameservers"] if len(ns) <= _NAMESERVER_WIDTH
            ]
        return db_fields

    def _reusable_sync(
        self,
        session: Session,
        record: WhoisRecord | None,
        projects: Collection[uuid.UUID],
    ) -> bool:
        """A fresh record that a target of each of `projects` already holds."""
        if record is None or not self._is_cache_fresh(record):
            return False
        wanted = set(projects)
        if not wanted:
            return True
        holders = session.scalars(
            select(Target.project_id)
            .where(
                Target.whois_record_id == record.id,
                Target.project_id.in_(wanted),
            )
            .distinct()
        ).all()
        return set(holders) == wanted

    def _is_cache_fresh(self, record: WhoisRecord) -> bool:
        if not record.queried_at:
            return False
        age = utc_now() - record.queried_at
        return age < timedelta(days=self.cache_ttl_days)

    async def _sync_nameservers(
        self,
        session: AsyncSession,
        record_id: uuid.UUID,
        nameservers: list[str] | None,
    ) -> None:
        """Replace nameserver rows for a WHOIS record."""
        await session.execute(
            delete(WhoisNameserver).where(WhoisNameserver.whois_record_id == record_id)
        )
        for ns in nameservers or []:
            _ns = ns.strip().lower()
            if _ns:
                session.add(WhoisNameserver(whois_record_id=record_id, nameserver=_ns))

    def _sync_nameservers_sync(
        self,
        session: Session,
        record_id: uuid.UUID,
        nameservers: list[str] | None,
    ) -> None:
        """Replace nameserver rows for a WHOIS record (sync)."""
        session.execute(
            delete(WhoisNameserver).where(WhoisNameserver.whois_record_id == record_id)
        )
        for ns in nameservers or []:
            _ns = ns.strip().lower()
            if _ns:
                session.add(WhoisNameserver(whois_record_id=record_id, nameserver=_ns))

    def _reconstruct_response(self, record: WhoisRecord) -> WhoisResponse:
        data = record.parsed_data
        if not data:
            msg = "No parsed data stored for the record."
            raise WhoisLookupError(msg)

        match record.lookup_type:
            case WhoisLookupType.DOMAIN:
                return WhoisDomainResponse.model_validate(data)
            case WhoisLookupType.IP:
                return WhoisIPResponse.model_validate(data)
            case WhoisLookupType.ASN:
                return WhoisASNResponse.model_validate(data)
            case _:
                msg = f"Unknown lookup type: {record.lookup_type}"
                raise WhoisLookupError(msg)

    def _detect_type(self, query: str):
        """Detect the target type from a query string."""
        target_type = validate_target(query)
        if not target_type:
            msg = f"Cannot determine WHOIS lookup type for: {query}"
            raise WhoisValidationError(msg)
        return target_type

    # Correlation queries

    async def find_by_registrant(
        self,
        session: AsyncSession,
        registrant_name: str,
        limit: int = MAX_CORRELATION_RECORDS,
        *,
        where: ColumnElement[bool] | None = None,
    ) -> list[WhoisRecord]:
        """Records whose registrant matches by registrant_key."""
        key = registrant_key(registrant_name)
        if not key:
            return []
        result = await session.execute(
            select(WhoisRecord)
            .where(WhoisRecord.registrant_name != "")
            .where(_REGISTRANT_KEY_SQL.in_([key]))
            .where(true() if where is None else where)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def find_by_registrar(
        self,
        session: AsyncSession,
        registrar_name: str,
        limit: int = MAX_CORRELATION_RECORDS,
        *,
        where: ColumnElement[bool] | None = None,
    ) -> list[WhoisRecord]:
        result = await session.execute(
            select(WhoisRecord)
            .where(WhoisRecord.registrar_name == registrar_name)
            .where(WhoisRecord.registrar_name != "")
            .where(true() if where is None else where)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def find_by_network(
        self,
        session: AsyncSession,
        network_cidr: str,
        limit: int = MAX_CORRELATION_RECORDS,
        *,
        where: ColumnElement[bool] | None = None,
    ) -> list[WhoisRecord]:
        result = await session.execute(
            select(WhoisRecord)
            .where(WhoisRecord.network_cidr == network_cidr)
            .where(WhoisRecord.network_cidr != "")
            .where(true() if where is None else where)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def find_by_nameserver(
        self,
        session: AsyncSession,
        nameserver: str,
        limit: int = MAX_CORRELATION_RECORDS,
        *,
        where: ColumnElement[bool] | None = None,
    ) -> list[WhoisRecord]:
        result = await session.execute(
            select(WhoisRecord)
            .join(WhoisNameserver, WhoisNameserver.whois_record_id == WhoisRecord.id)
            .where(WhoisNameserver.nameserver == nameserver.strip().lower())
            .distinct()
            .where(true() if where is None else where)
            .limit(limit)
        )
        return list(result.scalars().all())

    def ensure_ready(self) -> None:
        try:
            self._provider.refresh_if_stale(BOOTSTRAP_MAX_AGE_DAYS)
        except RDAPProviderError as e:
            if not self._provider.is_bootstrapped:
                msg = f"Failed to initialize WHOIS service: {e}"
                raise WhoisLookupError(msg) from e
            logger.warning(f"Failed to refresh bootstrap data: {e}")
