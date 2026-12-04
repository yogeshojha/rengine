"""Connector registration, traffic ingest and queue-to-scan dispatch."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException, status
from redis.exceptions import RedisError
from sqlalchemy import (
    and_,
    cast,
    delete,
    func,
    literal_column,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, array, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import not_found
from app.config import API_V1_PREFIX, settings
from app.services import scan_deltas as stored_deltas
from connectors import auth, handoff
from connectors.base import CLIENT_DIR
from connectors.handoff import Handoff
from connectors.ingest import Prepared, prepare
from connectors.notice import notices_for
from connectors.registry import connector as connector_for
from connectors.registry import connectors as all_connectors
from mcp import links
from shared.definitions.bounty_programs import ScopeState
from shared.definitions.connectors import (
    ACTION_KIND_LABELS,
    ACTION_TTL_MINUTES,
    HANDOFF_KINDS,
    INGESTED_TOOLS,
    LOUD_NOTICES,
    MANUAL_RUN_LABEL,
    MAX_ACTION_BATCH,
    MAX_CANDIDATE_SCAN,
    MAX_NOTICE_BATCH,
    MAX_PENDING_ACTIONS,
    MAX_PICKER_TARGETS,
    MAX_QUEUE,
    MAX_SCOPE_HOSTS,
    NOTICE_LABELS,
    NOTICE_ORDER,
    PRESENCE_SECONDS,
    SAFE_METHODS,
    CandidateState,
    NoticeKind,
    presence_key,
    state_for,
)
from shared.definitions.domains import (
    IGNORED_DOMAINS,
    PRIVATE_TLDS,
    RELATED_REASON_DETAIL,
    RELATED_REASON_LABELS,
    RelatedReason,
    owning_zone,
    registrable_domain,
    target_zone,
)
from shared.definitions.endpoints import EndpointSource, parse_url
from shared.definitions.rescan import SeedKind, stages_for
from shared.definitions.surface import SurfaceDimension
from shared.definitions.vulnerabilities import Protocol, Scanner, Severity
from shared.enums.scan import SCAN_TERMINAL_STATUSES, ScanScope, ScanStatus
from shared.models.bounty_program import BountyProgram, BountyScope
from shared.models.connector import (
    ActionRead,
    CandidatePage,
    CandidateRead,
    Connector,
    ConnectorAction,
    ConnectorCandidate,
    ConnectorCreate,
    ConnectorCreated,
    ConnectorHost,
    ConnectorRead,
    ConnectorScope,
    ConnectorUpdate,
    DiscoveredDomain,
    FindingRecorded,
    FindingReport,
    HandoffRequest,
    HandoffResult,
    HostFacts,
    IngestRequest,
    IngestResult,
    NoticeRead,
    TargetAdded,
    TargetOption,
)
from shared.models.endpoint import Endpoint, EndpointResponse
from shared.models.http_asset import HttpAsset
from shared.models.scan import Scan, ScanCreate, SeedAsset
from shared.models.scan_context import ScanContext
from shared.models.scan_engine import ScanEngine
from shared.models.subdomain import Subdomain
from shared.models.target import Target
from shared.models.user import User
from shared.models.vulnerability import Vulnerability
from shared.redis import async_client
from shared.services import proxy_sync
from shared.services.asset_query import QuerySyntaxError, lead_cache
from shared.services.asset_query.tokens import token
from shared.services.asset_query.withheld import values_withheld
from shared.services.credential_access import launch_refusal, may_use
from shared.services.scan_resolve import redact_message, unseal_headers
from shared.services.scan_scope import census_only, covers
from shared.services.secret_values import by_host, on_hosts, values_for, withheld_text
from shared.utils.datetime import utc_now
from shared.utils.text import strip_control
from tools.nuclei.parser import fingerprint

_DIMENSION = SurfaceDimension.ENDPOINTS.value
_VULN_TAB = SurfaceDimension.VULNERABILITIES.value
PAGE_SIZE = 50
_RANK = (
    cast(ConnectorCandidate.notices, JSONB).has_any(array(tuple(LOUD_NOTICES))).desc(),
    ConnectorCandidate.target_id.is_not(None).desc(),
    ConnectorCandidate.param_count.desc(),
    ConnectorCandidate.last_seen_at.desc(),
)
MAX_DISCOVERED = 40
MAX_DISCOVERED_HOSTNAMES = 12
MAX_FLAGGED = 20
MAX_CANDIDATE_HOSTS = 30
_PROXY_ONLY = and_(
    func.jsonb_array_length(cast(Endpoint.sources, JSONB)) == 1,
    cast(Endpoint.sources, JSONB).has_key(EndpointSource.PROXY.value),
)


class ConnectorError(RuntimeError):
    """The connector configuration is not valid."""


def _as_url(host: str) -> str:
    """Scope entries are URLs."""
    value = host.strip()
    return value if value.startswith(("http://", "https://")) else f"https://{value}"


def _host_matches(host: str, value: str) -> bool:
    value = value.lower().strip().rstrip(".")
    return bool(value) and (host == value or host.endswith(f".{value}"))


def _under(column, value: str):
    return or_(column == value, column.endswith(f".{value}"))


def _refuse_missing(found: int, ids: list[uuid.UUID], noun: str) -> None:
    """Refuse a selection holding an id the project does not hold."""
    if found < len(set(ids)):
        raise not_found(noun=noun)


def _handoff_host(item: Handoff) -> str:
    try:
        return urlsplit(item.url).hostname or ""
    except ValueError:
        return ""


class ConnectorService:
    def __init__(self, session: AsyncSession):
        self.session = session

    # registration ---------------------------------------------------------

    def catalog(self) -> list[dict]:
        return [
            {**c.spec(), "download_url": self.client_url(c.kind)}
            for c in all_connectors().values()
        ]

    @staticmethod
    def client_url(kind: str) -> str | None:
        spec = connector_for(kind)
        if spec is None or not spec.client_file:
            return None
        return f"{API_V1_PREFIX}/connectors/client/{kind}"

    @staticmethod
    def client_path(kind: str) -> Path | None:
        spec = connector_for(kind)
        if spec is None or not spec.client_file:
            return None
        path = CLIENT_DIR / spec.client_file
        return path if path.is_file() else None

    async def list(self, project_id: uuid.UUID) -> list[ConnectorRead]:
        rows = (
            (
                await self.session.execute(
                    select(Connector)
                    .where(Connector.project_id == project_id)
                    .order_by(Connector.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        owned = await self._owned_domains(project_id)
        forbidden = await self.forbidden_hosts(project_id)
        return [await self._read(row, owned=owned, forbidden=forbidden) for row in rows]

    async def get(self, connector_id: uuid.UUID, project_id: uuid.UUID) -> Connector:
        row = await self.session.get(Connector, connector_id)
        if row is None or row.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found."
            )
        return row

    async def create(
        self, data: ConnectorCreate, created_by: uuid.UUID
    ) -> ConnectorCreated:
        spec = connector_for(data.kind)
        if spec is None:
            msg = f"Unknown connector {data.kind!r}."
            raise ConnectorError(msg)
        existing = await self.session.scalar(
            select(Connector.id).where(
                Connector.project_id == data.project_id, Connector.kind == data.kind
            )
        )
        if existing is not None:
            msg = f"{spec.title} is connected to this project."
            raise ConnectorError(msg)
        secret, token_hash, prefix = auth.mint()
        row = Connector(
            project_id=data.project_id,
            kind=data.kind,
            name=(data.name or "").strip() or spec.title,
            token_hash=token_hash,
            token_prefix=prefix,
            only_known_hosts=data.only_known_hosts,
            ingest_tools=[t for t in data.ingest_tools if t in INGESTED_TOOLS]
            or sorted(INGESTED_TOOLS),
            capture_bodies=data.capture_bodies,
            include_static=data.include_static,
            scan_safe_methods_only=data.scan_safe_methods_only,
            context_id=data.context_id,
            restore_credentials=data.restore_credentials,
            created_by=created_by,
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return ConnectorCreated(
            connector=await self._read(row),
            secret=secret,
        )

    async def update(
        self, connector_id: uuid.UUID, project_id: uuid.UUID, data: ConnectorUpdate
    ) -> ConnectorRead:
        row = await self.get(connector_id, project_id)
        fields = data.model_dump(exclude_unset=True)
        if "ingest_tools" in fields and fields["ingest_tools"] is not None:
            fields["ingest_tools"] = [
                t for t in fields["ingest_tools"] if t in INGESTED_TOOLS
            ] or sorted(INGESTED_TOOLS)
        for key, value in fields.items():
            if value is not None or key == "context_id":
                setattr(row, key, value)
        row.updated_at = utc_now()
        await self.session.commit()
        await self.session.refresh(row)
        return await self._read(row)

    async def rotate(
        self, connector_id: uuid.UUID, project_id: uuid.UUID
    ) -> ConnectorCreated:
        row = await self.get(connector_id, project_id)
        secret, token_hash, prefix = auth.mint()
        row.token_hash, row.token_prefix, row.updated_at = token_hash, prefix, utc_now()
        await self.session.commit()
        await self._mark_offline(row.id)
        await self.session.refresh(row)
        return ConnectorCreated(
            connector=await self._read(row),
            secret=secret,
        )

    async def delete(self, connector_id: uuid.UUID, project_id: uuid.UUID) -> None:
        row = await self.get(connector_id, project_id)
        await self.session.delete(row)
        await self.session.commit()

    async def authenticate(self, secret: str | None) -> Connector | None:
        if not secret or not auth.looks_like_token(secret):
            return None
        row = await self.session.scalar(
            select(Connector).where(Connector.token_hash == auth.fingerprint(secret))
        )
        if row is None or row.created_by is None:
            return None
        issuer = await self.session.get(User, row.created_by)
        if issuer is None or not issuer.is_active or not issuer.is_superuser:
            return None
        if not row.paused:
            await self._mark_online(row.id)
        return row

    @staticmethod
    async def _mark_online(connector_id: uuid.UUID) -> None:
        try:
            await async_client().set(
                presence_key(connector_id), "1", ex=PRESENCE_SECONDS
            )
        except RedisError:
            return

    @staticmethod
    async def _online(connector_id: uuid.UUID) -> bool:
        try:
            return bool(await async_client().exists(presence_key(connector_id)))
        except RedisError:
            return False

    @staticmethod
    async def _mark_offline(connector_id: uuid.UUID) -> None:
        try:
            await async_client().delete(presence_key(connector_id))
        except RedisError:
            return

    # ingest ---------------------------------------------------------------

    async def ingest(self, row: Connector, payload: IngestRequest) -> IngestResult:
        now = utc_now()
        batch = prepare(
            payload.items,
            include_static=row.include_static,
            ingest_tools=list(row.ingest_tools or []),
        )
        targets = (
            await self._program_targets(payload.program_id, row.project_id)
            if payload.program_id
            else await self._targets_all(row.project_id)
        )
        chosen = await self._chosen_target(payload.target_id, row.project_id)
        forbidden = await self.forbidden_hosts(row.project_id)
        kept: list[tuple[Prepared, uuid.UUID | None]] = []
        dropped = batch.rejected
        for item in batch.prepared:
            host = item.parsed.host
            target_id = (
                chosen.id
                if chosen is not None and proxy_sync.holds(chosen, host)
                else self._resolve_target(host, targets)
            )
            if target_id is None and row.only_known_hosts:
                dropped += 1
                continue
            kept.append((item, target_id))

        covered = await self._covered_targets(
            row.project_id, {t for _, t in kept if t is not None}
        )
        known = await self._known_shapes(
            row.project_id, [(i.parsed.host, i.shape) for i, _ in kept]
        )
        rows = [
            self._candidate_row(
                row,
                item,
                target_id,
                known.get((item.parsed.host, item.shape)),
                target_id in covered,
                now,
                self._forbidden(item.parsed.host, forbidden) is not None,
            )
            for item, target_id in kept
        ]
        flagged = [
            {
                "url": data["url"],
                "notices": data["notices"],
                "status_code": data["status_code"],
            }
            for data in rows
            if set(data["notices"]) & LOUD_NOTICES
        ][:MAX_FLAGGED]
        novel = await self._upsert(rows) if rows else 0

        row.requests_seen += batch.seen
        row.dropped_out_of_scope += dropped
        row.last_seen_at = now
        client = strip_control(payload.client or "") if payload.client else ""
        row.last_client = (client or row.last_client or "")[:120] or None
        if row.record_hosts:
            await self._record_hosts(row, batch.hosts_seen, targets, now)
        row.candidates = await self._count(row.id)
        await self.session.commit()

        recorded = await self._sync_endpoints(row, [r["signature"] for r in rows])
        queued = await self._count(row.id, states=(CandidateState.NEW.value,))
        return IngestResult(
            accepted=len(kept),
            novel=novel,
            dropped=dropped,
            queued=queued,
            recorded=recorded,
            flagged=flagged,
        )

    def _candidate_row(
        self,
        row: Connector,
        item: Prepared,
        target_id: uuid.UUID | None,
        known_params: set[str] | None,
        covered: bool,
        now,
        out_of_scope: bool = False,
    ) -> dict:
        parsed = item.parsed
        known = known_params is not None
        return {
            "id": uuid.uuid4(),
            "connector_id": row.id,
            "project_id": row.project_id,
            "target_id": target_id,
            "signature": item.signature,
            "url": parsed.url,
            "scheme": parsed.scheme,
            "host": parsed.host,
            "port": parsed.port,
            "path": item.shape,
            "dir_path": parsed.dir_path,
            "filename": parsed.filename,
            "extension": parsed.extension,
            "depth": parsed.depth,
            "methods": item.methods,
            "params": list(item.params),
            "param_count": len(item.params),
            "endpoint_class": item.endpoint_class,
            "interests": item.interests,
            "notices": notices_for(
                interests=item.interests,
                methods=item.methods,
                status_code=item.status_code,
                known=known,
                covered=covered,
                new_params=known and bool(set(item.params) - known_params),
                out_of_scope=out_of_scope,
            ),
            "status_code": item.status_code,
            "content_type": item.content_type,
            "content_length": item.content_length,
            "title": item.title,
            "authenticated": item.authenticated,
            "source_tool": item.source_tool,
            "request_sample": item.request_sample if row.capture_bodies else None,
            "known": known,
            "state": CandidateState.NEW.value,
            "hits": item.hits,
            "first_seen_at": item.observed_at or now,
            "last_seen_at": item.observed_at or now,
        }

    async def _upsert(self, rows: list[dict]) -> int:
        """Upsert by signature."""
        rows.sort(key=lambda r: r["signature"])
        stmt = insert(ConnectorCandidate).values(rows)
        inserted = await self.session.scalars(
            stmt.on_conflict_do_update(
                constraint="uq_connector_candidate_signature",
                set_={
                    "hits": ConnectorCandidate.hits + stmt.excluded.hits,
                    "last_seen_at": stmt.excluded.last_seen_at,
                    "methods": stmt.excluded.methods,
                    "status_code": stmt.excluded.status_code,
                    "content_type": stmt.excluded.content_type,
                    "content_length": stmt.excluded.content_length,
                    "title": func.coalesce(
                        stmt.excluded.title, ConnectorCandidate.title
                    ),
                    "notices": stmt.excluded.notices,
                    "known": stmt.excluded.known,
                    "target_id": func.coalesce(
                        stmt.excluded.target_id, ConnectorCandidate.target_id
                    ),
                    "request_sample": func.coalesce(
                        ConnectorCandidate.request_sample, stmt.excluded.request_sample
                    ),
                    "authenticated": ConnectorCandidate.authenticated
                    | stmt.excluded.authenticated,
                },
            ).returning(literal_column("xmax = 0"))
        )
        return sum(1 for fresh in inserted if fresh)

    async def _sync_endpoints(self, row: Connector, signatures: list[str]) -> int:
        """Record the shapes as endpoints of each target's covering scan."""
        if not signatures:
            return 0
        candidates = (
            (
                await self.session.execute(
                    select(ConnectorCandidate).where(
                        ConnectorCandidate.connector_id == row.id,
                        ConnectorCandidate.signature.in_(signatures),
                        ConnectorCandidate.target_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        by_target: dict[uuid.UUID, list[ConnectorCandidate]] = {}
        for candidate in candidates:
            by_target.setdefault(candidate.target_id, []).append(candidate)
        recorded = 0
        touched: set[uuid.UUID] = set()
        for target_id, rows in by_target.items():
            result = await self.session.run_sync(
                proxy_sync.sync_target,
                connector=row,
                target_id=target_id,
                candidates=rows,
                bump=False,
            )
            if result is not None and (result.created or result.updated):
                recorded += result.created + result.updated
                touched.add(target_id)
        if touched:
            await lead_cache.bump(touched)
        return recorded

    async def _covered_targets(
        self, project_id: uuid.UUID, target_ids: set[uuid.UUID]
    ) -> set[uuid.UUID]:
        """Targets a settled census scan has recorded endpoints for."""
        if not target_ids:
            return set()
        rows = await self.session.execute(
            select(Scan.target_id)
            .where(
                Scan.project_id == project_id,
                Scan.target_id.in_(target_ids),
                Scan.status.in_(SCAN_TERMINAL_STATUSES),
                census_only(),
                covers(Endpoint, _DIMENSION),
            )
            .distinct()
        )
        return {row[0] for row in rows.all()}

    async def _known_shapes(
        self, project_id: uuid.UUID, pairs: list[tuple[str, str]]
    ) -> dict[tuple[str, str], set[str]]:
        """Scan-recorded host and shape pairs with their parameter names."""
        wanted = sorted(set(pairs))
        if not wanted:
            return {}
        rows = await self.session.execute(
            select(Endpoint.host, Endpoint.shape, Endpoint.params).where(
                Endpoint.project_id == project_id,
                tuple_(Endpoint.host, Endpoint.shape).in_(wanted),
                ~_PROXY_ONLY,
            )
        )
        known: dict[tuple[str, str], set[str]] = {}
        for host, shape, params in rows.all():
            known.setdefault((host, shape), set()).update(params or [])
        return known

    async def attach_targets(self, row: Connector) -> set[uuid.UUID]:
        """Attach unassigned shapes and hosts to the targets that now match."""
        targets = await self._targets_all(row.project_id)
        hosts = {
            h
            for (h,) in (
                await self.session.execute(
                    select(ConnectorCandidate.host)
                    .where(
                        ConnectorCandidate.connector_id == row.id,
                        ConnectorCandidate.target_id.is_(None),
                    )
                    .distinct()
                )
            ).all()
        }
        hosts.update(
            h
            for (h,) in (
                await self.session.execute(
                    select(ConnectorHost.host)
                    .where(
                        ConnectorHost.connector_id == row.id,
                        ConnectorHost.target_id.is_(None),
                    )
                    .distinct()
                )
            ).all()
        )
        by_target: dict[uuid.UUID, list[str]] = {}
        for host in hosts:
            target_id = self._resolve_target(host, targets)
            if target_id is not None:
                by_target.setdefault(target_id, []).append(host)
        if not by_target:
            return set()
        for target_id, names in by_target.items():
            await self.session.execute(
                update(ConnectorCandidate)
                .where(
                    ConnectorCandidate.connector_id == row.id,
                    ConnectorCandidate.target_id.is_(None),
                    ConnectorCandidate.host.in_(names),
                )
                .values(target_id=target_id)
            )
            await self.session.execute(
                update(ConnectorHost)
                .where(
                    ConnectorHost.connector_id == row.id,
                    ConnectorHost.target_id.is_(None),
                    ConnectorHost.host.in_(names),
                )
                .values(target_id=target_id)
            )
        await self.session.commit()
        signatures = [
            s
            for (s,) in (
                await self.session.execute(
                    select(ConnectorCandidate.signature).where(
                        ConnectorCandidate.connector_id == row.id,
                        ConnectorCandidate.target_id.in_(by_target),
                    )
                )
            ).all()
        ]
        await self._sync_endpoints(row, signatures)
        return set(by_target)

    async def attach_project(self, project_id: uuid.UUID) -> None:
        """Attach every connector's unassigned shapes and hosts in the project."""
        rows = (
            (
                await self.session.execute(
                    select(Connector).where(Connector.project_id == project_id)
                )
            )
            .scalars()
            .all()
        )
        for row in rows:
            await self.attach_targets(row)

    async def _record_hosts(
        self, row: Connector, counts: dict[str, int], targets, now
    ) -> None:
        """The hostname ledger."""
        if not counts:
            return
        rows = [
            {
                "id": uuid.uuid4(),
                "connector_id": row.id,
                "project_id": row.project_id,
                "host": host,
                "registrable": registrable_domain(host),
                "target_id": self._resolve_target(host, targets),
                "requests": hits,
                "dismissed": False,
                "first_seen_at": now,
                "last_seen_at": now,
            }
            for host, hits in sorted(counts.items())
        ]
        stmt = insert(ConnectorHost).values(rows)
        await self.session.execute(
            stmt.on_conflict_do_update(
                constraint="uq_connector_host",
                set_={
                    "requests": ConnectorHost.requests + stmt.excluded.requests,
                    "last_seen_at": stmt.excluded.last_seen_at,
                    "target_id": func.coalesce(
                        stmt.excluded.target_id, ConnectorHost.target_id
                    ),
                },
            )
        )

    async def _owned_domains(self, project_id: uuid.UUID) -> set[str]:
        return {
            target_zone(t.target_value) for t in await self._targets_all(project_id)
        }

    async def discovered(
        self,
        connector_id: uuid.UUID,
        project_id: uuid.UUID,
        owned: set[str] | None = None,
        forbidden: dict[str, str] | None = None,
    ) -> list[DiscoveredDomain]:
        """Domains this proxy reached that no target covers, vendors and noise removed."""
        await self.get(connector_id, project_id)
        if owned is None:
            owned = await self._owned_domains(project_id)
        hosts = (
            (
                await self.session.execute(
                    select(ConnectorHost).where(
                        ConnectorHost.connector_id == connector_id,
                        ConnectorHost.target_id.is_(None),
                        ConnectorHost.dismissed.is_(False),
                        ConnectorHost.registrable != "",
                    )
                )
            )
            .scalars()
            .all()
        )
        if forbidden is None:
            forbidden = await self.forbidden_hosts(project_id)
        grouped: dict[str, list[ConnectorHost]] = {}
        for host in hosts:
            domain = host.registrable
            if owning_zone(domain, owned) or domain in IGNORED_DOMAINS:
                continue
            if domain.rsplit(".", 1)[-1] in PRIVATE_TLDS:
                continue
            grouped.setdefault(domain, []).append(host)

        out = [
            DiscoveredDomain(
                domain=domain,
                reason=RelatedReason.PROXY_TRAFFIC.value,
                reason_label=RELATED_REASON_LABELS[RelatedReason.PROXY_TRAFFIC.value],
                reason_detail=RELATED_REASON_DETAIL[RelatedReason.PROXY_TRAFFIC.value],
                hostnames=sorted(h.host for h in members)[:MAX_DISCOVERED_HOSTNAMES],
                hostname_count=len(members),
                requests=sum(h.requests for h in members),
                out_of_scope=(
                    self._forbidden(domain, forbidden)
                    or self._covers_forbidden(domain, forbidden)
                )
                is not None,
                program=self._forbidden(domain, forbidden)
                or self._covers_forbidden(domain, forbidden),
                first_seen_at=min(h.first_seen_at for h in members),
                last_seen_at=max(h.last_seen_at for h in members),
            )
            for domain, members in grouped.items()
        ]
        out.sort(
            key=lambda d: (not d.out_of_scope, -d.requests, -d.hostname_count, d.domain)
        )
        return out[:MAX_DISCOVERED]

    async def dismiss_domain(
        self, connector_id: uuid.UUID, project_id: uuid.UUID, domain: str
    ) -> int:
        await self.get(connector_id, project_id)
        result = await self.session.execute(
            update(ConnectorHost)
            .where(
                ConnectorHost.connector_id == connector_id,
                ConnectorHost.registrable == domain.strip().lower(),
            )
            .values(dismissed=True)
        )
        await self.session.commit()
        return result.rowcount or 0

    async def add_target(
        self,
        connector_id: uuid.UUID,
        project_id: uuid.UUID,
        created_by: uuid.UUID,
        domain: str,
    ) -> TargetAdded:
        """Promote a discovered domain to a target, then re-attribute the hosts under it."""
        from app.services.target import TargetService  # noqa: PLC0415

        row = await self.get(connector_id, project_id)
        value = domain.strip().lower()
        if not registrable_domain(value):
            msg = f"{domain!r} is not a domain."
            raise ConnectorError(msg)
        program = self._forbidden(value, await self.forbidden_hosts(project_id))
        if program:
            msg = f"{value} is out of scope for {program}."
            raise ConnectorError(msg)
        targets = await TargetService(self.session).ensure_targets(
            [value], project_id, created_by, attach=False
        )
        if not targets:
            msg = "Target not created."
            raise ConnectorError(msg)
        target_id = targets[0].id
        attached = await self.session.scalar(
            select(func.count())
            .select_from(ConnectorCandidate)
            .where(
                ConnectorCandidate.connector_id == row.id,
                ConnectorCandidate.target_id.is_(None),
                _under(ConnectorCandidate.host, value),
            )
        )
        await self.attach_targets(row)
        return TargetAdded(
            target_id=target_id,
            target_value=value,
            attached=attached or 0,
        )

    async def _programs(
        self, project_id: uuid.UUID
    ) -> list[tuple[uuid.UUID, str, int]]:
        """Programs whose scope resolved to a target in this project."""
        rows = (
            await self.session.execute(
                select(
                    BountyProgram.id,
                    BountyProgram.name,
                    func.count(func.distinct(Target.id)),
                )
                .join(BountyScope, BountyScope.program_id == BountyProgram.id)
                .join(Target, Target.target_value == BountyScope.target_value)
                .where(Target.project_id == project_id)
                .group_by(BountyProgram.id, BountyProgram.name)
                .order_by(BountyProgram.name)
            )
        ).all()
        return [(i, n, c) for i, n, c in rows]

    async def forbidden_hosts(self, project_id: uuid.UUID) -> dict[str, str]:
        """Host patterns a program forbids, and which program forbids them."""
        rows = (
            await self.session.execute(
                select(BountyScope.asset_identifier, BountyProgram.name)
                .join(BountyProgram, BountyProgram.id == BountyScope.program_id)
                .where(
                    BountyScope.scope_state == ScopeState.OUT_OF_SCOPE.value,
                    BountyScope.program_id.in_(
                        select(BountyScope.program_id)
                        .join(Target, Target.target_value == BountyScope.target_value)
                        .where(Target.project_id == project_id)
                    ),
                )
            )
        ).all()
        out: dict[str, str] = {}
        for identifier, program in rows:
            value = (identifier or "").strip().lower().removeprefix("*.").rstrip("/")
            for prefix in ("https://", "http://"):
                value = value.removeprefix(prefix)
            value = value.split("/", 1)[0]
            if value:
                out.setdefault(value, program)
        return out

    @staticmethod
    def _forbidden(host: str, patterns: dict[str, str]) -> str | None:
        """The program that forbids this exact host, or a parent of it."""
        for pattern, program in patterns.items():
            if _host_matches(host, pattern):
                return program
        return None

    @staticmethod
    def _covers_forbidden(domain: str, patterns: dict[str, str]) -> str | None:
        """The program that forbids something *under* this domain."""
        for pattern, program in patterns.items():
            if _host_matches(pattern, domain):
                return program
        return None

    async def _targets_all(self, project_id: uuid.UUID) -> list[proxy_sync.Holding]:
        rows = await self.session.execute(
            select(*proxy_sync.HOLDING_COLUMNS).where(Target.project_id == project_id)
        )
        return list(rows.all())

    # reading --------------------------------------------------------------

    async def candidates(
        self,
        connector_id: uuid.UUID,
        project_id: uuid.UUID,
        *,
        state: str | None = None,
        host: str | None = None,
        notice: str | None = None,
        flagged: bool | None = None,
        search: str | None = None,
        page: int = 1,
    ) -> CandidatePage:
        await self.get(connector_id, project_id)
        base = select(ConnectorCandidate).where(
            ConnectorCandidate.connector_id == connector_id
        )
        if state:
            base = base.where(ConnectorCandidate.state == state)
        if host:
            base = base.where(ConnectorCandidate.host == host)
        if notice:
            base = base.where(
                cast(ConnectorCandidate.notices, JSONB).contains([notice])
            )
        if flagged:
            base = base.where(
                cast(ConnectorCandidate.notices, JSONB).has_any(
                    array(tuple(LOUD_NOTICES))
                )
            )
        if search:
            base = base.where(ConnectorCandidate.url.ilike(f"%{search.strip()}%"))
        total = await self.session.scalar(
            select(func.count()).select_from(base.subquery())
        )
        rows = (
            (
                await self.session.execute(
                    base.order_by(*_RANK)
                    .offset((max(page, 1) - 1) * PAGE_SIZE)
                    .limit(PAGE_SIZE)
                )
            )
            .scalars()
            .all()
        )
        counts = dict(
            (
                await self.session.execute(
                    select(ConnectorCandidate.state, func.count())
                    .where(ConnectorCandidate.connector_id == connector_id)
                    .group_by(ConnectorCandidate.state)
                )
            ).all()
        )
        hosts = [
            {"host": h, "count": c, "unknown": u or 0}
            for h, c, u in (
                await self.session.execute(
                    select(
                        ConnectorCandidate.host,
                        func.count(),
                        func.count().filter(ConnectorCandidate.known.is_(False)),
                    )
                    .where(ConnectorCandidate.connector_id == connector_id)
                    .group_by(ConnectorCandidate.host)
                    .order_by(func.count().desc())
                    .limit(MAX_CANDIDATE_HOSTS)
                )
            ).all()
        ]
        return CandidatePage(
            rows=[self._candidate_read(r) for r in rows],
            total=total or 0,
            counts=dict(counts),
            hosts=hosts,
        )

    async def _pending_actions(self, connector_id: uuid.UUID) -> int:
        return (
            await self.session.scalar(
                select(func.count())
                .select_from(ConnectorAction)
                .where(
                    ConnectorAction.connector_id == connector_id,
                    ConnectorAction.delivered_at.is_(None),
                )
            )
            or 0
        )

    async def _queue_actions(self, row: Connector, actions: list[ConnectorAction]):
        if not actions:
            msg = "Nothing selected."
            raise ConnectorError(msg)
        if await self._pending_actions(row.id) + len(actions) > MAX_PENDING_ACTIONS:
            msg = f"The action queue holds {MAX_PENDING_ACTIONS}. Wait for the proxy to collect them."
            raise ConnectorError(msg)
        self.session.add_all(actions)
        await self.session.commit()
        return len(actions)

    async def handoff(
        self,
        connector_id: uuid.UUID,
        project_id: uuid.UUID,
        body: HandoffRequest,
        scope=None,
        user: User | None = None,
    ) -> HandoffResult:
        """Queue one request per chosen row for the proxy to collect."""
        row = await self.get(connector_id, project_id)
        if body.kind not in HANDOFF_KINDS:
            msg = f"Unknown tool {body.kind!r}."
            raise ConnectorError(msg)
        picked, built = await self._built(row, project_id, body, scope)
        built = built[: body.limit]
        if not built:
            msg = (
                "None of the selected rows carries an HTTP request."
                if picked
                else "Nothing selected."
            )
            raise ConnectorError(msg)
        restorable = await self._restorable(
            {item.scan_id for item in built if item.scan_id}, user
        )
        queued = await self._queue_actions(
            row,
            [
                ConnectorAction(
                    connector_id=row.id,
                    kind=body.kind,
                    url=item.url[:2000],
                    method=item.method[:16],
                    label=item.label,
                    request=item.request,
                    response=item.response,
                    notes=item.notes,
                    color=item.color,
                    scan_id=item.scan_id if item.scan_id in restorable else None,
                )
                for item in built
            ],
        )
        return HandoffResult(
            queued=queued,
            skipped=picked - len(built),
            tool=ACTION_KIND_LABELS.get(body.kind, body.kind),
            online=await self._online(connector_id),
        )

    async def _restorable(
        self, scan_ids: set[uuid.UUID], user: User | None
    ) -> set[uuid.UUID]:
        """The runs whose sealed headers the user may hand to the proxy."""
        if not scan_ids or user is None:
            return set()
        if user.is_superuser:
            return scan_ids
        runs = (
            await self.session.execute(
                select(
                    Scan.id,
                    Scan.created_by,
                    Scan.context_id,
                    Scan.engine_id,
                    Scan.execution_config,
                ).where(Scan.id.in_(scan_ids))
            )
        ).all()
        context_ids = {r.context_id for r in runs if r.context_id}
        engine_ids = {r.engine_id for r in runs if r.engine_id}
        contexts = {
            c.id: c
            for c in (
                await self.session.execute(
                    select(ScanContext).where(ScanContext.id.in_(context_ids))
                )
            ).scalars()
        }
        engines = {
            e.id: e
            for e in (
                await self.session.execute(
                    select(ScanEngine).where(ScanEngine.id.in_(engine_ids))
                )
            ).scalars()
        }
        allowed: set[uuid.UUID] = set()
        for run in runs:
            context = contexts.get(run.context_id)
            engine = engines.get(run.engine_id)
            sealed = bool((run.execution_config or {}).get("headers"))
            if (
                sealed
                or (run.context_id and context is None)
                or (run.engine_id and engine is None)
            ):
                permitted = may_use(run.created_by, user.id, False)
            else:
                permitted = (
                    launch_refusal(
                        engine=engine, context=context, user_id=user.id, superuser=False
                    )
                    is None
                )
            if permitted:
                allowed.add(run.id)
        return allowed

    async def _built(
        self, row: Connector, project_id: uuid.UUID, body: HandoffRequest, scope
    ) -> tuple[int, list[Handoff]]:
        """How many rows were chosen, and the request of each that carries one."""
        items: list[Handoff | None] = []
        items.extend(
            handoff.from_finding(v, link=self._finding_link(v))
            for v in await self._rows(
                Vulnerability, body.finding_ids, project_id, "Finding"
            )
        )
        assets = await self._rows(HttpAsset, body.asset_ids, project_id, "Web asset")
        assets.extend(await self._host_assets(body.host_ids, project_id))
        items.extend(handoff.from_asset(a) for a in assets)
        endpoints = await self._rows(
            Endpoint, body.endpoint_ids, project_id, "Endpoint"
        )
        if body.filter is not None and scope is not None:
            from app.services.endpoint import EndpointService  # noqa: PLC0415

            try:
                filtered = await EndpointService(self.session).pick(
                    scope, body.filter, body.limit
                )
            except QuerySyntaxError as exc:
                raise ConnectorError(exc.message) from None
            endpoints.extend(filtered)
        responses = await self._responses([e.id for e in endpoints])
        items.extend(handoff.from_endpoint(e, responses.get(e.id)) for e in endpoints)
        if body.candidate_ids:
            picked = (
                (
                    await self.session.execute(
                        select(ConnectorCandidate).where(
                            ConnectorCandidate.connector_id == row.id,
                            ConnectorCandidate.id.in_(body.candidate_ids),
                        )
                    )
                )
                .scalars()
                .all()
            )
            items.extend(handoff.from_candidate(c) for c in picked)
        built = [item for item in items if item is not None]
        if values_withheld():
            built = await self._withheld(built, project_id)
        return len(items), built

    async def _withheld(
        self, items: list[Handoff], project_id: uuid.UUID
    ) -> list[Handoff]:
        """Each request and response with the project's secret values masked."""
        hosts = {_handoff_host(item) for item in items}
        project_scans = select(Scan.id).where(Scan.project_id == project_id)
        rows = await self.session.execute(
            on_hosts(lambda column: column.in_(project_scans), hosts)
        )
        found = by_host(rows.all())
        masked = []
        for item in items:
            values = values_for(found, _handoff_host(item))
            masked.append(
                replace(
                    item,
                    request=withheld_text(item.request, values),
                    response=withheld_text(item.response, values),
                    notes=withheld_text(item.notes, values),
                )
            )
        return masked

    async def _rows(
        self, model, ids: list[uuid.UUID], project_id: uuid.UUID, noun: str
    ) -> list:
        if not ids:
            return []
        rows = list(
            (
                await self.session.execute(
                    select(model).where(
                        model.id.in_(ids), model.project_id == project_id
                    )
                )
            )
            .scalars()
            .all()
        )
        _refuse_missing(len(rows), ids, noun)
        return rows

    async def _host_assets(
        self, host_ids: list[uuid.UUID], project_id: uuid.UUID
    ) -> list[HttpAsset]:
        """Every web asset of the chosen hosts, in their own scans."""
        if not host_ids:
            return []
        found = (
            await self.session.execute(
                select(Subdomain.scan_id, Subdomain.name).where(
                    Subdomain.id.in_(host_ids), Subdomain.project_id == project_id
                )
            )
        ).all()
        _refuse_missing(len(found), host_ids, "Web asset")
        pairs = [(r.scan_id, r.name) for r in found]
        if not pairs:
            return []
        return list(
            (
                await self.session.execute(
                    select(HttpAsset)
                    .where(tuple_(HttpAsset.scan_id, HttpAsset.host).in_(list(pairs)))
                    .order_by(HttpAsset.host, HttpAsset.port)
                )
            )
            .scalars()
            .all()
        )

    async def _responses(
        self, endpoint_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, EndpointResponse]:
        if not endpoint_ids:
            return {}
        rows = (
            (
                await self.session.execute(
                    select(EndpointResponse).where(
                        EndpointResponse.endpoint_id.in_(endpoint_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        return {r.endpoint_id: r for r in rows}

    @staticmethod
    def _finding_link(finding: Vulnerability) -> str:
        query = (
            f"{token('template', '=', finding.template_id)} "
            f"{token('location', '=', finding.matched_at)}"
        )
        return links.scan_tab(settings.ui_base_url, finding.scan_id, _VULN_TAB, query)

    async def take_notices(self, row: Connector) -> list[NoticeRead]:
        """Loud notices not yet delivered."""
        pending = (
            (
                await self.session.execute(
                    select(ConnectorCandidate)
                    .where(
                        ConnectorCandidate.connector_id == row.id,
                        ConnectorCandidate.notified_at.is_(None),
                        cast(ConnectorCandidate.notices, JSONB).has_any(
                            array(tuple(LOUD_NOTICES))
                        ),
                    )
                    .order_by(ConnectorCandidate.last_seen_at.desc())
                    .limit(MAX_NOTICE_BATCH)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        now = utc_now()
        out: list[NoticeRead] = []
        for candidate in pending:
            candidate.notified_at = now
            loudest = next(
                (n for n in NOTICE_ORDER if n in (candidate.notices or [])), None
            )
            if loudest is None:
                continue
            out.append(
                NoticeRead(
                    kind=loudest,
                    label=NOTICE_LABELS.get(loudest, loudest),
                    url=candidate.url,
                    host=candidate.host,
                    status_code=candidate.status_code,
                    seen_at=candidate.last_seen_at,
                )
            )
        await self.session.commit()
        return out

    async def record_finding(
        self, row: Connector, report: FindingReport, created_by: uuid.UUID | None
    ) -> FindingRecorded:
        """Record a manually confirmed finding."""
        parsed = parse_url(report.url)
        if parsed is None:
            msg = "The URL could not be parsed."
            raise ConnectorError(msg)
        if report.severity not in {s.value for s in Severity}:
            msg = f"Unknown severity {report.severity!r}."
            raise ConnectorError(msg)
        owner = proxy_sync.holder(await self._targets_all(row.project_id), parsed.host)
        if owner is None:
            msg = f"{parsed.host} does not belong to a target in this project. Add the target first."
            raise ConnectorError(msg)
        target_id, target_value = owner.id, owner.target_value

        scan_id = await self._manual_run(row, target_id, created_by)
        title = strip_control(report.title).strip() or "Manual finding"
        template_id = f"manual:{row.kind}"
        mark = fingerprint(Scanner.MANUAL.value, template_id, title, parsed.url)
        existing = await self.session.scalar(
            select(Vulnerability.id).where(
                Vulnerability.scan_id == scan_id, Vulnerability.fingerprint == mark
            )
        )
        if existing is None:
            finding = Vulnerability(
                scan_id=scan_id,
                target_id=target_id,
                project_id=row.project_id,
                fingerprint=mark,
                scanner=Scanner.MANUAL.value,
                template_id=template_id,
                template_name=title,
                severity=report.severity,
                protocol=Protocol.HTTP.value,
                matched_at=parsed.url,
                host=parsed.host,
                port=parsed.port,
                scheme=parsed.scheme,
                description=self._evidence(report.notes),
                request=self._evidence(report.request),
                response=self._evidence(report.response),
            )
            self.session.add(finding)
            await self.session.commit()
            stored = finding.id
        else:
            stored = existing
        total = await self.session.scalar(
            select(func.count())
            .select_from(Vulnerability)
            .where(Vulnerability.scan_id == scan_id)
        )
        return FindingRecorded(
            finding_id=stored,
            scan_id=scan_id,
            target_value=target_value,
            total=total or 0,
        )

    @staticmethod
    def _evidence(text: str | None) -> str | None:
        if not text:
            return None
        return redact_message(strip_control(text))

    async def _manual_run(
        self, row: Connector, target_id: uuid.UUID, created_by: uuid.UUID | None
    ) -> uuid.UUID:
        """One run per connector and target, holding what a person found by hand."""
        label = f"{MANUAL_RUN_LABEL} · {row.name}"[:200]
        existing = await self.session.scalar(
            select(Scan.id)
            .where(
                Scan.project_id == row.project_id,
                Scan.target_id == target_id,
                Scan.scope == ScanScope.FOCUSED.value,
                cast(Scan.execution_config, JSONB)["connector"].astext == str(row.id),
            )
            .order_by(Scan.created_at.desc())
            .limit(1)
        )
        if existing:
            return existing
        now = utc_now()
        run = Scan(
            project_id=row.project_id,
            target_id=target_id,
            engine_id=None,
            engine_name=label,
            scope=ScanScope.FOCUSED.value,
            status=ScanStatus.COMPLETED.value,
            execution_config={"manual": True, "connector": str(row.id)},
            started_at=now,
            completed_at=now,
            created_by=created_by,
        )
        self.session.add(run)
        await self.session.commit()
        return run.id

    async def take_actions(self, row: Connector) -> list[ActionRead]:
        """Collected by the proxy, delivered once."""
        cutoff = utc_now() - timedelta(minutes=ACTION_TTL_MINUTES)
        await self.session.execute(
            delete(ConnectorAction).where(
                ConnectorAction.connector_id == row.id,
                ConnectorAction.delivered_at.is_(None),
                ConnectorAction.created_at < cutoff,
            )
        )
        pending = (
            (
                await self.session.execute(
                    select(ConnectorAction)
                    .where(
                        ConnectorAction.connector_id == row.id,
                        ConnectorAction.delivered_at.is_(None),
                    )
                    .order_by(ConnectorAction.created_at)
                    .limit(MAX_ACTION_BATCH)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        now = utc_now()
        for action in pending:
            action.delivered_at = now
        headers = (
            await self._run_headers({a.scan_id for a in pending if a.scan_id})
            if row.restore_credentials
            else {}
        )
        out = [
            ActionRead(
                kind=a.kind,
                url=a.url,
                method=a.method,
                label=a.label,
                request=handoff.restore_headers(a.request, headers.get(a.scan_id, {})),
                response=a.response,
                notes=a.notes,
                color=a.color,
            )
            for a in pending
        ]
        await self.session.commit()
        return out

    async def _run_headers(
        self, scan_ids: set[uuid.UUID]
    ) -> dict[uuid.UUID, dict[str, str]]:
        """The header values each run sent, unsealed."""
        if not scan_ids:
            return {}
        rows = (
            await self.session.execute(
                select(Scan.id, Scan.execution_config).where(Scan.id.in_(scan_ids))
            )
        ).all()
        return {
            scan_id: unseal_headers((config or {}).get("headers"))
            for scan_id, config in rows
        }

    # acting ---------------------------------------------------------------

    async def set_state(
        self,
        connector_id: uuid.UUID,
        project_id: uuid.UUID,
        ids: list[uuid.UUID],
        state: str,
    ) -> int:
        await self.get(connector_id, project_id)
        if state not in {s.value for s in CandidateState}:
            msg = f"Unknown state {state!r}."
            raise ConnectorError(msg)
        result = await self.session.execute(
            update(ConnectorCandidate)
            .where(
                ConnectorCandidate.connector_id == connector_id,
                ConnectorCandidate.id.in_(ids),
            )
            .values(state=state)
        )
        await self.session.commit()
        return result.rowcount or 0

    async def scan(
        self,
        connector_id: uuid.UUID,
        project_id: uuid.UUID,
        created_by: uuid.UUID,
        ids: list[uuid.UUID] | None = None,
    ) -> list:
        """Dispatch the chosen shapes as one focused scan per target."""
        from app.services.rescan import focused_overrides  # noqa: PLC0415
        from app.services.scan import ScanService  # noqa: PLC0415

        row = await self.get(connector_id, project_id)
        query = select(ConnectorCandidate).where(
            ConnectorCandidate.connector_id == connector_id,
            ConnectorCandidate.state == CandidateState.NEW.value,
        )
        if ids:
            query = query.where(ConnectorCandidate.id.in_(ids))
        picked = (await self.session.execute(query.limit(MAX_QUEUE))).scalars().all()
        if row.scan_safe_methods_only:
            picked = [
                c
                for c in picked
                if not c.methods or any(m.upper() in SAFE_METHODS for m in c.methods)
            ]
        picked = self._in_scope(picked, await self.forbidden_hosts(project_id))
        owners = await self._targets_by_id(
            {c.target_id for c in picked if c.target_id is not None}, project_id
        )
        by_target: dict[uuid.UUID, list[ConnectorCandidate]] = {}
        for candidate in picked:
            owner = owners.get(candidate.target_id)
            if owner is not None and proxy_sync.holds(owner, candidate.host):
                group = by_target.setdefault(owner.id, [])
                if len(group) < MAX_CANDIDATE_SCAN:
                    group.append(candidate)
        if not by_target:
            msg = "No queued shape belongs to a target in this project."
            raise ConnectorError(msg)
        scans = []
        service = ScanService(self.session)
        for target_id, group in by_target.items():
            scan = await service.create(
                ScanCreate(
                    engine_id=None,
                    context_id=row.context_id,
                    target_id=target_id,
                    overrides=focused_overrides(list(stages_for(_DIMENSION))),
                    seed_assets=[
                        SeedAsset(
                            kind=SeedKind.URL.value,
                            value=c.url,
                            source=EndpointSource.PROXY.value,
                        )
                        for c in group
                    ],
                    dimension=_DIMENSION,
                ),
                project_id,
                created_by,
            )
            await self.session.execute(
                update(ConnectorCandidate)
                .where(ConnectorCandidate.id.in_([c.id for c in group]))
                .values(state=CandidateState.QUEUED.value, scan_id=scan.id)
            )
            scans.append(scan)
            row.scans_launched += 1
            row.last_scan_at = utc_now()
            await self.session.commit()
        return scans

    # helpers --------------------------------------------------------------

    def _in_scope(
        self, picked: list[ConnectorCandidate], forbidden: dict[str, str]
    ) -> list[ConnectorCandidate]:
        """The picked shapes no program forbids."""
        kept, refused = [], None
        for candidate in picked:
            program = self._forbidden(candidate.host, forbidden)
            if program is None and NoticeKind.OUT_OF_SCOPE.value not in (
                candidate.notices or []
            ):
                kept.append(candidate)
            elif refused is None or (program and not refused[1]):
                refused = (candidate.host, program)
        if refused is not None and not kept:
            host, program = refused
            msg = (
                f"{host} is out of scope for {program}."
                if program
                else f"{host} is out of scope."
            )
            raise ConnectorError(msg)
        return kept

    async def _program_targets(
        self, program_id: uuid.UUID, project_id: uuid.UUID
    ) -> list[proxy_sync.Holding]:
        ids = (
            select(Target.id)
            .join(BountyScope, BountyScope.target_value == Target.target_value)
            .where(
                Target.project_id == project_id,
                BountyScope.program_id == program_id,
                BountyScope.scope_state == ScopeState.IN_SCOPE.value,
            )
        )
        rows = await self.session.execute(
            select(*proxy_sync.HOLDING_COLUMNS).where(Target.id.in_(ids))
        )
        return list(rows.all())

    async def _targets_by_id(
        self, target_ids: set[uuid.UUID], project_id: uuid.UUID
    ) -> dict[uuid.UUID, Target]:
        if not target_ids:
            return {}
        rows = await self.session.execute(
            select(Target).where(
                Target.id.in_(target_ids), Target.project_id == project_id
            )
        )
        return {t.id: t for t in rows.scalars().all()}

    async def _chosen_target(
        self, target_id: uuid.UUID | None, project_id: uuid.UUID
    ) -> Target | None:
        """The target the operator picked in the proxy, if it belongs to this project."""
        if target_id is None:
            return None
        target = await self.session.get(Target, target_id)
        return target if target and target.project_id == project_id else None

    async def target_options(self, row: Connector) -> list[TargetOption]:
        """The picker the proxy shows while testing."""
        covering = dict(
            (
                await self.session.execute(
                    select(Scan.target_id, Scan.id)
                    .distinct(Scan.target_id)
                    .where(
                        Scan.project_id == row.project_id,
                        Scan.status.in_(SCAN_TERMINAL_STATUSES),
                        census_only(),
                        covers(Endpoint, _DIMENSION),
                    )
                    .order_by(
                        Scan.target_id,
                        func.coalesce(Scan.started_at, Scan.created_at).desc(),
                    )
                )
            )
            .tuples()
            .all()
        )
        held = await stored_deltas.held(
            self.session, _DIMENSION, list(covering.values())
        )
        rows = [
            (identifier, value, kind, held.get(covering.get(identifier), 0))
            for identifier, value, kind in (
                await self.session.execute(
                    select(Target.id, Target.target_value, Target.target_type)
                    .where(Target.project_id == row.project_id)
                    .order_by(Target.target_value)
                    .limit(MAX_PICKER_TARGETS)
                )
            ).all()
        ]
        options = [
            TargetOption(
                id=identifier,
                value=value,
                target_type=str(getattr(kind, "value", kind)),
                kind="target",
                scanned=endpoints > 0,
                endpoints=endpoints,
            )
            for identifier, value, kind, endpoints in rows
        ]
        options.extend(
            TargetOption(
                id=identifier,
                value=name,
                target_type="program",
                kind="program",
                targets=count,
            )
            for identifier, name, count in await self._programs(row.project_id)
        )
        return options

    async def program_scope(
        self, row: Connector, program_id: uuid.UUID
    ) -> ConnectorScope:
        """A program's scope rules."""
        rows = (
            await self.session.execute(
                select(
                    BountyScope.asset_identifier,
                    BountyScope.scope_state,
                    BountyProgram.name,
                )
                .join(BountyProgram, BountyProgram.id == BountyScope.program_id)
                .where(
                    BountyScope.program_id == program_id,
                    BountyScope.program_id.in_(
                        select(BountyScope.program_id)
                        .join(Target, Target.target_value == BountyScope.target_value)
                        .where(Target.project_id == row.project_id)
                    ),
                )
            )
        ).all()
        if not rows:
            msg = "No scope recorded for this program in this project."
            raise ConnectorError(msg)
        include: set[str] = set()
        exclude: set[str] = set()
        name = rows[0][2]
        for identifier, state, _ in rows:
            value = (identifier or "").strip().removeprefix("*.")
            if not value:
                continue
            if state == ScopeState.OUT_OF_SCOPE.value:
                exclude.add(value)
            else:
                include.add(value)
        return ConnectorScope(
            target_value=name,
            include=sorted(_as_url(v) for v in include),
            exclude=sorted(_as_url(v) for v in exclude),
            hosts_known=len(include),
            truncated=False,
            from_program=name,
            from_scope_rules=True,
        )

    async def scope_for(self, row: Connector, target_id: uuid.UUID) -> ConnectorScope:
        """Scope rules for the proxy: known hostnames plus program exclusions."""
        target = await self.session.get(Target, target_id)
        if target is None or target.project_id != row.project_id:
            msg = "The target does not belong to this project."
            raise ConnectorError(msg)

        hosts = [
            name
            for (name,) in (
                await self.session.execute(
                    select(Subdomain.name)
                    .where(Subdomain.target_id == target.id)
                    .distinct()
                    .order_by(Subdomain.name)
                    .limit(MAX_SCOPE_HOSTS + 1)
                )
            ).all()
        ]
        truncated = len(hosts) > MAX_SCOPE_HOSTS
        hosts = hosts[:MAX_SCOPE_HOSTS]
        include = {target.target_value, *hosts}

        program = None
        exclude: set[str] = set()
        rows = (
            await self.session.execute(
                select(
                    BountyScope.asset_identifier,
                    BountyScope.scope_state,
                    BountyProgram.name,
                )
                .join(BountyProgram, BountyProgram.id == BountyScope.program_id)
                .where(BountyScope.target_value == target.target_value)
            )
        ).all()
        for identifier, state, name in rows:
            value = (identifier or "").strip().removeprefix("*.")
            if not value:
                continue
            program = program or name
            if state == ScopeState.OUT_OF_SCOPE.value:
                exclude.add(value)
            else:
                include.add(value)

        return ConnectorScope(
            target_value=target.target_value,
            include=sorted(_as_url(h) for h in include if h),
            exclude=sorted(_as_url(h) for h in exclude if h),
            hosts_known=len(hosts),
            truncated=truncated,
            from_program=program,
        )

    async def host_facts(self, row: Connector, host: str) -> HostFacts:
        """Scan-recorded shapes on a host and the ones this proxy opened."""
        name = (host or "").strip().lower()
        if not name:
            msg = "No host given."
            raise ConnectorError(msg)
        owner = proxy_sync.holder(await self._targets_all(row.project_id), name)
        target_id = owner.id if owner else None
        target_value = owner.target_value if owner else None
        covered = bool(
            target_id and await self._covered_targets(row.project_id, {target_id})
        )

        scanned = {
            shape
            for (shape,) in (
                await self.session.execute(
                    select(Endpoint.shape)
                    .where(
                        Endpoint.project_id == row.project_id,
                        Endpoint.host == name,
                        ~_PROXY_ONLY,
                    )
                    .distinct()
                )
            ).all()
        }
        seen = {
            shape
            for (shape,) in (
                await self.session.execute(
                    select(ConnectorCandidate.path).where(
                        ConnectorCandidate.connector_id == row.id,
                        ConnectorCandidate.host == name,
                    )
                )
            ).all()
        }
        visited = len(scanned & seen)
        return HostFacts(
            host=name,
            target_value=target_value,
            covered=covered,
            known_endpoints=len(scanned),
            visited=visited,
            unvisited=len(scanned) - visited,
        )

    @staticmethod
    def _resolve_target(
        host: str, targets: list[proxy_sync.Holding]
    ) -> uuid.UUID | None:
        owner = proxy_sync.holder(targets, host)
        return owner.id if owner else None

    async def _count(
        self, connector_id: uuid.UUID, states: tuple[str, ...] | None = None
    ) -> int:
        query = (
            select(func.count())
            .select_from(ConnectorCandidate)
            .where(ConnectorCandidate.connector_id == connector_id)
        )
        if states:
            query = query.where(ConnectorCandidate.state.in_(states))
        return await self.session.scalar(query) or 0

    def _candidate_read(self, row: ConnectorCandidate) -> CandidateRead:
        return CandidateRead(
            id=row.id,
            target_id=row.target_id,
            url=row.url,
            host=row.host,
            path=row.path,
            methods=list(row.methods or []),
            params=list(row.params or []),
            param_count=row.param_count,
            endpoint_class=row.endpoint_class,
            notices=list(row.notices or []),
            status_code=row.status_code,
            content_type=row.content_type,
            content_length=row.content_length,
            title=row.title,
            authenticated=row.authenticated,
            source_tool=row.source_tool,
            request_sample=row.request_sample,
            known=row.known,
            state=row.state,
            hits=row.hits,
            scan_id=row.scan_id,
            first_seen_at=row.first_seen_at,
            last_seen_at=row.last_seen_at,
        )

    async def _read(
        self,
        row: Connector,
        owned: set[str] | None = None,
        forbidden: dict[str, str] | None = None,
    ) -> ConnectorRead:
        now = utc_now()
        minutes = (
            (now - row.last_seen_at).total_seconds() / 60 if row.last_seen_at else None
        )
        notices = cast(ConnectorCandidate.notices, JSONB)
        counted = (
            await self.session.execute(
                select(
                    func.count().filter(
                        ConnectorCandidate.state == CandidateState.NEW.value
                    ),
                    func.count().filter(ConnectorCandidate.known.is_(False)),
                    func.count().filter(
                        notices.contains([NoticeKind.UNSEEN_BY_SCANS.value])
                    ),
                    func.count().filter(ConnectorCandidate.target_id.is_(None)),
                    func.count().filter(notices.has_any(array(tuple(LOUD_NOTICES)))),
                    func.count().filter(
                        notices.contains([NoticeKind.OUT_OF_SCOPE.value])
                    ),
                ).where(ConnectorCandidate.connector_id == row.id)
            )
        ).one()
        queued, unseen, missed, unassigned, flagged, out_of_scope = counted
        discovered = len(
            await self.discovered(
                row.id, row.project_id, owned=owned, forbidden=forbidden
            )
        )
        return ConnectorRead(
            id=row.id,
            project_id=row.project_id,
            kind=row.kind,
            name=row.name,
            token_prefix=row.token_prefix,
            only_known_hosts=row.only_known_hosts,
            ingest_tools=list(row.ingest_tools or []),
            capture_bodies=row.capture_bodies,
            include_static=row.include_static,
            scan_safe_methods_only=row.scan_safe_methods_only,
            context_id=row.context_id,
            restore_credentials=row.restore_credentials,
            paused=row.paused,
            state=state_for(minutes, row.paused, await self._online(row.id)),
            requests_seen=row.requests_seen,
            candidates=row.candidates,
            queued=queued or 0,
            unseen=unseen or 0,
            missed=missed or 0,
            unassigned=unassigned or 0,
            flagged=flagged or 0,
            out_of_scope=out_of_scope or 0,
            discovered=discovered,
            pending_actions=await self._pending_actions(row.id),
            last_seen_at=row.last_seen_at,
            last_client=row.last_client,
            created_at=row.created_at,
        )
