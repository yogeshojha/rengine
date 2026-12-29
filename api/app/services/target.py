import asyncio
import contextlib
import csv
import functools
import io
import itertools
import logging
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy import delete as sa_delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from app.api.access import not_found, project_by_slug
from app.core.validation_errors import validation_detail
from app.services.infostealer import InfostealerService
from app.services.mobile_apps import MobileAppsService
from app.services.target_filters import (
    SignalName,
    SortDir,
    SortKey,
    apply_filters,
    apply_sort,
    signal_count_columns,
    with_whois_join,
)
from shared.definitions.activity import targets_added
from shared.definitions.constants import MAX_TARGETS_IMPORT
from shared.enums.activity import ActivityLevel
from shared.enums.scan import SCAN_OPEN_STATUSES
from shared.enums.target import (
    HOSTNAME_TARGET_TYPES,
    NETWORK_TARGET_TYPES,
    EnrichmentKind,
    TargetType,
)
from shared.enums.task_status import TaskStatus
from shared.models import (
    Organization,
    OrganizationSummary,
    Project,
    Tag,
    TagSummary,
    Target,
    TargetBulkCreate,
    TargetBulkCreateResponse,
    TargetCreate,
    TargetImportItem,
    TargetImportRequest,
    TargetImportResult,
    TargetRead,
    TargetSeed,
    TargetSeedRead,
    TargetSeedResult,
    TargetSeedWrite,
    TargetUpdate,
)
from shared.models.activity_log import ActivityEvent
from shared.models.bgp_summary import BgpSummaryRead, TargetBgpSummary
from shared.models.dns import DnsLookup, DnsLookupRead, DnsRecordRead
from shared.models.export import Export
from shared.models.ripestat import (
    RIPEStatAbuseContact,
    RIPEStatAnnouncedPrefix,
    RIPEStatASNNeighbour,
    RIPEStatASOverview,
    RIPEStatNetworkInfo,
    RIPEStatPrefixOverview,
    RIPEStatRelatedPrefix,
)
from shared.models.scan import Scan
from shared.models.target import MAX_DISPLAY_NAME_LEN, MAX_TARGET_VALUE_LEN
from shared.models.target_seed import TargetSeedRejection
from shared.models.whois import WhoisRecordRead, WhoisRecordSummary
from shared.schemas.target_detail import (
    AbuseContactDetail,
    AnnouncedPrefixDetail,
    ASNNeighbourDetail,
    ASOverviewDetail,
    EnrichmentRefreshResponse,
    NetworkInfoDetail,
    PrefixOverviewDetail,
    RelatedPrefixDetail,
    TargetBgpDetailResponse,
    TargetDetailRead,
    TargetDnsDetailResponse,
)
from shared.services import target_seeds
from shared.services.activity_log import ActivityLogService
from shared.services.celery_dispatch import (
    dispatch_dns_lookups,
    dispatch_infostealer_lookups,
    dispatch_mobile_app_lookups,
    dispatch_ripestat_enrichment,
    dispatch_whois_lookups,
)
from shared.services.organization import get_or_create_organization
from shared.services.project_access import ProjectSet, may_open, scoped
from shared.services.retention import purge_files
from shared.services.tag import get_or_create_tag
from shared.utils.datetime import utc_now
from shared.utils.text import counted
from shared.utils.validation import (
    extract_asn_number,
    normalize_target_value,
    unrecognised_target,
    validate_target,
)
from tools.dnsx.service import DnsxService

MAX_CSV_MB = 10

_CSV_TARGET = ("target_value", "target", "value", "domain", "ip")
_CSV_TAGS = ("tags", "tag")
_CSV_ORGANIZATIONS = ("organizations", "organization", "orgs", "org")
_CSV_NAME = ("display_name", "name")
_CSV_SEEDS = ("seeds", "seed", "subdomains")
_CSV_POSITIONS = ["target_value", "tags", "organizations", "display_name"]

_VALUE_TOO_LONG = f"Target value is longer than {MAX_TARGET_VALUE_LEN} characters"
_NAME_TOO_LONG = f"Display name is longer than {MAX_DISPLAY_NAME_LEN} characters"


logger = logging.getLogger(__name__)

QUEUE_REFUSED = (
    "The task queue did not accept the lookup. "
    "Check that the worker services are running."
)


async def _queue(send: Callable[[list[str]], None], ids: list[str]) -> None:
    try:
        await asyncio.to_thread(send, ids)
    except Exception as exc:
        logger.warning("Enrichment dispatch failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=QUEUE_REFUSED
        ) from exc


@dataclass
class BulkTargetResult:
    import_result: TargetImportResult
    target: Target | None = None
    duplicate: bool = False


def _rejected(
    value: str,
    seen_in_batch: set[str],
    existing: dict[str, UUID],
    display_name: str | None = None,
) -> BulkTargetResult | None:
    """The result for a value no import may store, or None."""
    if not value:
        reason, duplicate = "Empty target value", False
    elif len(value) > MAX_TARGET_VALUE_LEN:
        reason, duplicate = _VALUE_TOO_LONG, False
    elif value in seen_in_batch:
        reason, duplicate = "Duplicate within import batch", True
    elif value in existing:
        reason, duplicate = "Target exists in this project", True
    elif validate_target(value) is None:
        reason, duplicate = unrecognised_target(value), False
    elif display_name and len(display_name) > MAX_DISPLAY_NAME_LEN:
        reason, duplicate = _NAME_TOO_LONG, False
    else:
        return None
    return BulkTargetResult(
        import_result=TargetImportResult(
            target_value=value,
            success=False,
            error=reason,
            duplicate=duplicate,
            target_id=existing.get(value),
        ),
        duplicate=duplicate,
    )


def _unique_by_id[T: (Organization, Tag)](rows: list[T]) -> list[T]:
    seen: set[UUID] = set()
    out: list[T] = []
    for row in rows:
        if row.id in seen:
            continue
        seen.add(row.id)
        out.append(row)
    return out


def _csv_value(row: list[str], columns: list[str], keys: tuple[str, ...]) -> str:
    """The cell under the first of these column names the sheet has."""
    for key in keys:
        if key in columns:
            index = columns.index(key)
            return row[index].strip() if index < len(row) else ""
    return ""


def _csv_list(
    row: list[str], columns: list[str], keys: tuple[str, ...], pattern: str = ","
) -> list[str]:
    value = _csv_value(row, columns, keys)
    if not value:
        return []
    parts = re.split(pattern, value) if pattern != "," else value.split(",")
    return [part.strip() for part in parts if part.strip()]


def _is_header(cells: list[str]) -> bool:
    """A row that names the target column and holds no target."""
    return any(cell in _CSV_TARGET for cell in cells) and not any(
        validate_target(normalize_target_value(cell)) for cell in cells if cell
    )


def _parse_csv(csv_text: str, limit: int) -> list[TargetImportItem]:
    """Rows as import items, read by header when the first row is one."""
    rows = csv.reader(io.StringIO(csv_text))
    first = next(rows, None)
    if first is None:
        return []
    header = [cell.lower().strip() for cell in first]
    if _is_header(header):
        columns = header
    else:
        columns = _CSV_POSITIONS
        rows = itertools.chain([first], rows)

    items: list[TargetImportItem] = []
    for row in rows:
        target_value = normalize_target_value(_csv_value(row, columns, _CSV_TARGET))
        if not target_value:
            continue
        items.append(
            TargetImportItem(
                target_value=target_value,
                tags=_csv_list(row, columns, _CSV_TAGS),
                organizations=_csv_list(row, columns, _CSV_ORGANIZATIONS),
                display_name=_csv_value(row, columns, _CSV_NAME) or None,
                seeds=_csv_list(row, columns, _CSV_SEEDS, pattern=r"[;,\s]+"),
            )
        )
        if len(items) > limit:
            break
    return items


def _org_tags(target: Target) -> tuple[list[OrganizationSummary], list[TagSummary]]:
    return (
        [
            OrganizationSummary(id=org.id, name=org.name, slug=org.slug)
            for org in target.organizations
        ],
        [
            TagSummary(id=tag.id, name=tag.name, slug=tag.slug, color=tag.color)
            for tag in target.tags
        ],
    )


def _bgp_summary(summary: TargetBgpSummary | None) -> BgpSummaryRead | None:
    if summary is None:
        return None
    return BgpSummaryRead(
        prefix_count=summary.prefix_count,
        peer_count=summary.peer_count,
        announced=summary.announced,
        asn=summary.asn,
        prefix=summary.prefix,
        holder=summary.holder,
        queried_at=summary.queried_at,
    )


class TargetService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self._activity = ActivityLogService(session)

    async def validate_target_value(self, target_value: str) -> TargetType | None:
        return validate_target(target_value)

    async def existing_targets(
        self, project_slug: str, values: list[str], *, access: ProjectSet
    ) -> dict[str, UUID]:
        """The project's targets whose value is one of the given values."""
        project = await project_by_slug(self.session, access, project_slug)
        if not values:
            return {}
        rows = await self.session.execute(
            select(Target.target_value, Target.id).where(
                Target.project_id == project.id, Target.target_value.in_(values)
            )
        )
        return dict(rows.all())

    async def get_target_counts(
        self,
        project_id: UUID,
        *,
        search: str | None = None,
        organization_ids: list[UUID] | None = None,
        tag_ids: list[UUID] | None = None,
        signal: SignalName | None = None,
    ) -> dict[str, int]:
        query = with_whois_join(
            select(Target.target_type, func.count(Target.id)).select_from(Target)
        ).where(Target.project_id == project_id)
        query = apply_filters(
            query,
            search=search,
            organization_ids=organization_ids,
            tag_ids=tag_ids,
            signal=signal,
        )
        result = await self.session.execute(query.group_by(Target.target_type))

        counts = {"all": 0} | {kind.value: 0 for kind in TargetType}

        for target_type, count in result.all():
            counts[target_type.value] = count
            counts["all"] += count

        return counts

    async def search_targets_by_value(
        self,
        target_value: str,
        projects: ProjectSet,
    ) -> Select:
        query = select(Target).where(
            Target.target_value.icontains(target_value, autoescape=True)
        )
        return scoped(query, projects, Target.project_id)

    async def list_targets(
        self,
        *,
        projects: ProjectSet,
        search: str | None = None,
        organization_ids: list[UUID] | None = None,
        tag_ids: list[UUID] | None = None,
        target_type: TargetType | None = None,
        signal: SignalName | None = None,
        sort_by: SortKey = "updated",
        sort_dir: SortDir = "desc",
    ) -> Select:
        query = scoped(with_whois_join(select(Target)), projects, Target.project_id)

        query = apply_filters(
            query,
            search=search,
            organization_ids=organization_ids,
            tag_ids=tag_ids,
            target_type=target_type,
            signal=signal,
        )

        return apply_sort(query, sort_by, sort_dir)

    async def get_target_stats(
        self,
        *,
        project_id: UUID,
        search: str | None = None,
        organization_ids: list[UUID] | None = None,
        tag_ids: list[UUID] | None = None,
        target_type: TargetType | None = None,
    ) -> dict[str, int]:
        query = with_whois_join(
            select(*signal_count_columns()).select_from(Target)
        ).where(Target.project_id == project_id)
        query = apply_filters(
            query,
            search=search,
            organization_ids=organization_ids,
            tag_ids=tag_ids,
            target_type=target_type,
            signal=None,
        )

        row = (await self.session.execute(query)).one()
        return dict(row._mapping)

    async def get_matching_target_ids(
        self,
        *,
        project_id: UUID,
        search: str | None = None,
        organization_ids: list[UUID] | None = None,
        tag_ids: list[UUID] | None = None,
        target_type: TargetType | None = None,
        signal: SignalName | None = None,
        limit: int = 10000,
    ) -> list[UUID]:
        query = with_whois_join(select(Target.id)).where(
            Target.project_id == project_id
        )
        query = apply_filters(
            query,
            search=search,
            organization_ids=organization_ids,
            tag_ids=tag_ids,
            target_type=target_type,
            signal=signal,
        )
        result = await self.session.execute(query.limit(limit))
        return list(result.scalars().all())

    async def bulk_enrich(
        self,
        target_ids: list[UUID],
        kind: EnrichmentKind,
        *,
        access: ProjectSet,
    ) -> int:
        targets = await self._bulk_targets(target_ids, access)
        eligible: list[Target] = []

        for target in targets:
            if kind == EnrichmentKind.WHOIS:
                target.whois_status = TaskStatus.PENDING
                target.whois_error = None
                eligible.append(target)
            elif (
                kind == EnrichmentKind.DNS
                and target.target_type in HOSTNAME_TARGET_TYPES
            ):
                target.dns_status = TaskStatus.PENDING
                target.dns_error = None
                eligible.append(target)
            elif (
                kind == EnrichmentKind.BGP
                and target.target_type in NETWORK_TARGET_TYPES
            ):
                target.bgp_status = TaskStatus.PENDING
                eligible.append(target)
            elif (
                kind == EnrichmentKind.INFOSTEALER
                and target.target_type in HOSTNAME_TARGET_TYPES
            ):
                target.infostealer_status = TaskStatus.PENDING
                target.infostealer_error = None
                eligible.append(target)
            elif (
                kind == EnrichmentKind.MOBILE_APPS
                and target.target_type in HOSTNAME_TARGET_TYPES
            ):
                target.mobile_apps_status = TaskStatus.PENDING
                target.mobile_apps_error = None
                eligible.append(target)
            else:
                continue
            target.updated_at = utc_now()

        await self.session.commit()

        ids = [str(t.id) for t in eligible]
        if ids:
            if kind == EnrichmentKind.WHOIS:
                await _queue(functools.partial(dispatch_whois_lookups, force=True), ids)
            elif kind == EnrichmentKind.DNS:
                await _queue(dispatch_dns_lookups, ids)
            elif kind == EnrichmentKind.INFOSTEALER:
                await _queue(dispatch_infostealer_lookups, ids)
            elif kind == EnrichmentKind.MOBILE_APPS:
                await _queue(dispatch_mobile_app_lookups, ids)
            else:
                await _queue(dispatch_ripestat_enrichment, ids)
        return len(ids)

    async def bulk_add_tags(
        self,
        target_ids: list[UUID],
        tag_names: list[str],
        user_id: str,
        *,
        access: ProjectSet,
    ) -> int:
        targets = await self._bulk_targets(target_ids, access)
        cache: dict[tuple, Tag] = {}

        for target in targets:
            existing = {tag.id for tag in target.tags}
            for name in tag_names:
                clean = name.strip()
                if not clean:
                    continue
                key = (target.project_id, clean.lower())
                tag = cache.get(key)
                if tag is None:
                    tag = await get_or_create_tag(
                        clean, target.project_id, user_id, self.session
                    )
                    cache[key] = tag
                if tag.id not in existing:
                    target.tags.append(tag)
                    existing.add(tag.id)
            target.updated_at = utc_now()

        await self.session.commit()
        return len(targets)

    async def bulk_add_organizations(
        self,
        target_ids: list[UUID],
        org_names: list[str],
        user_id: str,
        *,
        access: ProjectSet,
    ) -> int:
        targets = await self._bulk_targets(target_ids, access)
        cache: dict[tuple, Organization] = {}

        for target in targets:
            existing = {org.id for org in target.organizations}
            for name in org_names:
                clean = name.strip()
                if not clean:
                    continue
                key = (target.project_id, clean.lower())
                org = cache.get(key)
                if org is None:
                    org = await get_or_create_organization(
                        clean, target.project_id, user_id, self.session
                    )
                    cache[key] = org
                if org.id not in existing:
                    target.organizations.append(org)
                    existing.add(org.id)
            target.updated_at = utc_now()

        await self.session.commit()
        return len(targets)

    async def create_target(
        self, target_in: TargetCreate, user_id: str, *, access: ProjectSet
    ) -> TargetRead:
        target_value = normalize_target_value(target_in.target_value)
        if len(target_value) > MAX_TARGET_VALUE_LEN:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=_VALUE_TOO_LONG
            )
        target_type = validate_target(target_value)
        if not target_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=unrecognised_target(target_in.target_value),
            )

        project = await project_by_slug(self.session, access, target_in.project_slug)

        await self._check_duplicate_target(target_value, project.id)

        organizations = await self._get_or_create_organizations(
            target_in.organization_names, project.id, user_id
        )
        tags = await self._get_or_create_tags(target_in.tag_names, project.id, user_id)

        target = Target(
            target_value=target_value,
            target_type=target_type,
            display_name=target_in.display_name or None,
            project_id=project.id,
            created_by=user_id,
            organizations=organizations,
            tags=tags,
        )
        self.session.add(target)
        try:
            await self.session.commit()
        except IntegrityError as e:
            await self.session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target exists in this project.",
            ) from e
        await self.session.refresh(target)

        stored, _ = await self._write_seeds(target, target_in.seeds, replace=False)

        await self._activity.log_async(
            event=ActivityEvent.TARGET_CREATED,
            title="Target added",
            target_id=target.id,
            project_id=target.project_id,
            user_id=user_id,
            target_value=target.target_value,
        )
        await self.session.commit()

        await asyncio.to_thread(self._dispatch_post_target_creation, [target])
        await self._attach_connectors(target.project_id)

        return self._to_target_read(target, stored)

    async def missing_targets(self, values: list[str], project_id: UUID) -> list[str]:
        """The values among these that name no target of the project."""
        wanted = {v for v in (normalize_target_value(raw) for raw in values) if v}
        if not wanted:
            return []
        rows = await self.session.execute(
            select(Target.target_value).where(
                Target.project_id == project_id,
                col(Target.target_value).in_(sorted(wanted)),
            )
        )
        return sorted(wanted - set(rows.scalars().all()))

    async def ensure_targets(
        self, values: list[str], project_id: UUID, user_id, *, attach: bool = True
    ) -> list[Target]:
        """The project's targets for these values, creating any that do not exist yet."""
        wanted: dict[str, TargetType] = {}
        for raw in values:
            value = normalize_target_value(raw)
            if not value or value in wanted:
                continue
            if len(value) > MAX_TARGET_VALUE_LEN:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=_VALUE_TOO_LONG
                )
            target_type = validate_target(value)
            if not target_type:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=unrecognised_target(raw),
                )
            wanted[value] = target_type
        if not wanted:
            return []
        if await self.session.get(Project, project_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
            )

        rows = await self.session.execute(
            select(Target).where(
                Target.project_id == project_id,
                col(Target.target_value).in_(list(wanted)),
            )
        )
        found = {t.target_value: t for t in rows.scalars().all()}
        created: list[Target] = []
        for value, target_type in wanted.items():
            if value in found:
                continue
            target = Target(
                target_value=value,
                target_type=target_type,
                project_id=project_id,
                created_by=user_id,
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(target)
                    await self.session.flush()
            except IntegrityError:
                existing = await self.session.execute(
                    select(Target).where(
                        Target.project_id == project_id, Target.target_value == value
                    )
                )
                found[value] = existing.scalar_one()
                continue
            found[value] = target
            created.append(target)

        await self._log_added(created, project_id, user_id)
        await self.session.commit()
        await asyncio.to_thread(self._dispatch_post_target_creation, created)
        if created and attach:
            await self._attach_connectors(project_id)
        return [found[value] for value in wanted]

    async def _log_added(
        self, created: list[Target], project_id: UUID, user_id
    ) -> None:
        if not created:
            return
        if len(created) == 1:
            await self._activity.log_async(
                event=ActivityEvent.TARGET_CREATED,
                title="Target added",
                target_id=created[0].id,
                project_id=project_id,
                user_id=user_id,
                target_value=created[0].target_value,
            )
            return
        title, description = targets_added([t.target_value for t in created], "added")
        await self._activity.log_async(
            event=ActivityEvent.TARGET_BULK_IMPORTED,
            title=title,
            description=description,
            level=ActivityLevel.SUCCESS,
            project_id=project_id,
            user_id=user_id,
        )

    async def _seed_created(self, created: list[Target], lines: list[str]) -> None:
        """Each target keeps only the lines that fall inside its own scope."""
        if not lines or not created:
            return
        for target in created:
            with contextlib.suppress(HTTPException):
                await self._write_seeds(target, lines, replace=False)

    async def bulk_create_targets(
        self, bulk_in: TargetBulkCreate, user_id: str, *, access: ProjectSet
    ) -> TargetBulkCreateResponse:
        project = await project_by_slug(self.session, access, bulk_in.project_slug)

        items = [
            TargetImportItem(target_value=value, seeds=bulk_in.seeds)
            for value in bulk_in.targets
        ]
        return await self._import_items(
            project, items, bulk_in.organization_names, bulk_in.tag_names, user_id
        )

    async def _import_items(
        self,
        project: Project,
        items: list[TargetImportItem],
        organization_names: list[str],
        tag_names: list[str],
        user_id: str,
    ) -> TargetBulkCreateResponse:
        existing_targets_result = await self.session.execute(
            select(Target.target_value, Target.id).where(
                Target.project_id == project.id
            )
        )
        existing_target_values = dict(existing_targets_result.all())

        shared_organizations = await self._get_or_create_organizations(
            organization_names, project.id, user_id
        )
        shared_tags = await self._get_or_create_tags(tag_names, project.id, user_id)

        results: list[TargetImportResult] = []
        imported_count = 0
        failed_count = 0
        skipped_duplicates = 0
        seen_in_batch: set[str] = set()
        created_targets: list[Target] = []

        for item in items:
            result = await self._process_import_item(
                item=item,
                project_id=project.id,
                user_id=user_id,
                existing_target_values=existing_target_values,
                seen_in_batch=seen_in_batch,
                shared_organizations=shared_organizations,
                shared_tags=shared_tags,
            )

            results.append(result.import_result)

            if result.import_result.success:
                imported_count += 1
                if result.target:
                    created_targets.append(result.target)
            elif result.duplicate:
                skipped_duplicates += 1
            else:
                failed_count += 1

        await self.session.commit()
        by_id = {t.id: t for t in created_targets}
        for item, result in zip(items, results, strict=True):
            created = by_id.get(result.target_id) if result.success else None
            if created is not None and item.seeds:
                await self._seed_created([created], item.seeds)

        title, description = targets_added(
            [t.target_value for t in created_targets],
            "imported",
            skipped=skipped_duplicates,
            failed=failed_count,
        )
        await self._activity.log_async(
            event=ActivityEvent.TARGET_BULK_IMPORTED,
            title=title,
            description=description,
            level=ActivityLevel.SUCCESS
            if imported_count > 0
            else ActivityLevel.WARNING,
            project_id=project.id,
            user_id=user_id,
        )
        await self.session.commit()

        await asyncio.to_thread(self._dispatch_post_target_creation, created_targets)
        if created_targets:
            await self._attach_connectors(project.id)

        return TargetBulkCreateResponse(
            total=len(items),
            imported=imported_count,
            failed=failed_count,
            skipped_duplicates=skipped_duplicates,
            results=results,
        )

    # ---------- seeds ----------

    async def _seed_count(self, target_id: UUID) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(TargetSeed)
                .where(TargetSeed.target_id == target_id)
            )
        ).scalar_one()

    async def _write_seeds(
        self, target: Target, values: list[str], *, replace: bool
    ) -> tuple[int, TargetSeedResult]:
        """Store the lines this target accepts and name every line it does not."""
        seeds, rejected = target_seeds.parse(values, target)
        removed = 0
        if replace:
            keep = [seed.value for seed in seeds]
            statement = sa_delete(TargetSeed).where(TargetSeed.target_id == target.id)
            if keep:
                statement = statement.where(TargetSeed.value.notin_(keep))
            removed = (await self.session.execute(statement)).rowcount or 0
        held = set(
            (
                await self.session.execute(
                    select(TargetSeed.value).where(TargetSeed.target_id == target.id)
                )
            )
            .scalars()
            .all()
        )
        fresh = [seed for seed in seeds if seed.value not in held]
        total = len(held) + len(fresh)
        if total > target_seeds.MAX_TARGET_SEEDS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"A target holds at most {target_seeds.MAX_TARGET_SEEDS} seeds. "
                    f"This would store {total}."
                ),
            )
        if fresh:
            await self.session.execute(
                pg_insert(TargetSeed)
                .values(
                    [
                        {
                            "id": uuid4(),
                            "target_id": target.id,
                            "project_id": target.project_id,
                            "kind": seed.kind,
                            "value": seed.value,
                        }
                        for seed in fresh
                    ]
                )
                .on_conflict_do_nothing(constraint="uq_target_seed_value")
            )
        await self.session.commit()
        total = await self._seed_count(target.id)
        return total, TargetSeedResult(
            total=total,
            added=max(0, total - len(held)),
            removed=removed,
            rejected=[
                TargetSeedRejection(value=item.value, reason=item.reason)
                for item in rejected
            ],
        )

    async def list_seeds(
        self, target_id: str, *, access: ProjectSet
    ) -> list[TargetSeedRead]:
        target = await self._get_target_or_404(target_id, access)
        rows = (
            (
                await self.session.execute(
                    select(TargetSeed)
                    .where(TargetSeed.target_id == target.id)
                    .order_by(TargetSeed.kind, TargetSeed.value)
                )
            )
            .scalars()
            .all()
        )
        return [
            TargetSeedRead.model_validate(row, from_attributes=True) for row in rows
        ]

    async def write_seeds(
        self, target_id: str, data: TargetSeedWrite, *, access: ProjectSet
    ) -> TargetSeedResult:
        target = await self._get_target_or_404(target_id, access)
        _, result = await self._write_seeds(target, data.values, replace=data.replace)
        return result

    async def delete_seed(
        self, target_id: str, seed_id: UUID, *, access: ProjectSet
    ) -> None:
        target = await self._get_target_or_404(target_id, access)
        deleted = (
            await self.session.execute(
                sa_delete(TargetSeed).where(
                    TargetSeed.target_id == target.id, TargetSeed.id == seed_id
                )
            )
        ).rowcount
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Seed not found."
            )
        await self.session.commit()

    async def get_target(self, target_id: str, *, access: ProjectSet) -> TargetRead:
        target = await self._get_target_or_404(target_id, access)
        return self._to_target_read(target, await self._seed_count(target.id))

    async def update_target(
        self,
        target_id: str,
        target_in: TargetUpdate,
        user_id: str,
        *,
        access: ProjectSet,
    ) -> TargetRead:
        target = await self._get_target_or_404(target_id, access)

        if target_in.display_name is not None:
            target.display_name = target_in.display_name

        if target_in.organization_names is not None:
            organizations = await self._get_or_create_organizations(
                target_in.organization_names, target.project_id, user_id
            )
            target.organizations = organizations

        if target_in.tag_names is not None:
            tags = await self._get_or_create_tags(
                target_in.tag_names, target.project_id, user_id
            )
            target.tags = tags

        if target_in.seed_scans is not None:
            target.seed_scans = target_in.seed_scans
        if target_in.new_checks is not None:
            target.follow_new_checks(target_in.new_checks, UUID(str(user_id)))

        target.updated_at = utc_now()
        await self.session.commit()
        await self.session.refresh(target)

        return self._to_target_read(target, await self._seed_count(target.id))

    async def delete_target(self, target_id: str, *, access: ProjectSet) -> None:
        target = await self._get_target_or_404(target_id, access)

        running = (
            await self.session.execute(
                select(func.count())
                .select_from(Scan)
                .where(Scan.target_id == target.id, Scan.status.in_(SCAN_OPEN_STATUSES))
            )
        ).scalar_one()
        if running:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"{target.target_value} has {counted(running, 'unfinished scan')}. "
                    f"Cancel {'it' if running == 1 else 'them'} before deleting."
                ),
            )

        scans = list(
            (
                await self.session.execute(
                    select(Scan.id).where(Scan.target_id == target.id)
                )
            ).scalars()
        )
        exports = list(
            (
                await self.session.execute(
                    select(Export.id).where(
                        or_(Export.target_id == target.id, Export.scan_id.in_(scans))
                    )
                )
            ).scalars()
        )
        await self.session.execute(
            sa_delete(TargetBgpSummary).where(TargetBgpSummary.target_id == target.id)
        )

        await self.session.delete(target)
        await self.session.commit()
        await asyncio.to_thread(purge_files, scans, exports)

    async def import_targets_csv(
        self,
        project: Project,
        file: UploadFile,
        user_id: str,
        organization_names: list[str] | None = None,
        tag_names: list[str] | None = None,
    ) -> TargetBulkCreateResponse:
        if not file.filename or not file.filename.lower().endswith(".csv"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be CSV",
            )

        content = await file.read(MAX_CSV_MB * 1024 * 1024 + 1)
        if len(content) > MAX_CSV_MB * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"The CSV file is larger than the {MAX_CSV_MB} MB limit.",
            )
        try:
            csv_text = content.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be UTF-8 encoded.",
            ) from e

        targets_data = _parse_csv(csv_text, MAX_TARGETS_IMPORT)

        if not targets_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid targets in the CSV file.",
            )

        if len(targets_data) > MAX_TARGETS_IMPORT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"A CSV import holds at most {MAX_TARGETS_IMPORT} targets.",
            )

        return await self._import_items(
            project, targets_data, organization_names or [], tag_names or [], user_id
        )

    async def import_targets_structured(
        self, import_request: TargetImportRequest, user_id: str, *, access: ProjectSet
    ) -> TargetBulkCreateResponse:
        project = await project_by_slug(
            self.session, access, import_request.project_slug
        )
        return await self._import_items(
            project,
            import_request.targets,
            import_request.organization_names,
            import_request.tag_names,
            user_id,
        )

    async def get_target_detail(
        self, target_id: str, *, access: ProjectSet
    ) -> TargetDetailRead:
        target = await self._get_target_or_404(target_id, access)

        whois = None
        if target.whois_record:
            whois = WhoisRecordRead.model_validate(target.whois_record)

        dns = None
        if target.dns_lookup:
            dns = self._to_dns_lookup_read(target.dns_lookup)

        bgp = await self._build_bgp_detail(target)
        infostealer = await InfostealerService(self.session).summary(target.id)
        mobile_apps = await MobileAppsService(self.session).summary(target.id)
        organizations, tags = _org_tags(target)

        return TargetDetailRead(
            id=target.id,
            target_value=target.target_value,
            display_name=target.display_name,
            target_type=target.target_type,
            project_id=target.project_id,
            created_at=target.created_at,
            updated_at=target.updated_at,
            created_by=target.created_by,
            organizations=organizations,
            tags=tags,
            whois_status=target.whois_status,
            whois_error=target.whois_error,
            whois=whois,
            dns_status=target.dns_status,
            dns_error=target.dns_error,
            dns=dns,
            bgp_status=target.bgp_status,
            bgp=bgp,
            infostealer_status=target.infostealer_status,
            infostealer_error=target.infostealer_error,
            infostealer=infostealer,
            mobile_apps_status=target.mobile_apps_status,
            mobile_apps_error=target.mobile_apps_error,
            mobile_apps=mobile_apps,
        )

    async def get_target_dns(
        self, target_id: str, *, access: ProjectSet
    ) -> TargetDnsDetailResponse:
        target = await self._get_target_or_404(target_id, access)

        lookup = None
        if target.dns_lookup:
            lookup = self._to_dns_lookup_read(target.dns_lookup)

        return TargetDnsDetailResponse(
            target_id=target.id,
            target_type=target.target_type,
            status=target.dns_status,
            error=target.dns_error,
            lookup=lookup,
        )

    async def get_target_bgp(
        self, target_id: str, *, access: ProjectSet
    ) -> TargetBgpDetailResponse:
        target = await self._get_target_or_404(target_id, access)
        return await self._build_bgp_detail(target)

    async def refresh_target_dns(
        self, target_id: str, *, access: ProjectSet
    ) -> EnrichmentRefreshResponse:
        target = await self._get_target_or_404(target_id, access)

        if target.target_type not in HOSTNAME_TARGET_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_detail(
                    ["path", "target_id"],
                    "DNS lookup applies to domain and URL targets only.",
                ),
            )

        target.dns_status = TaskStatus.PENDING
        target.dns_error = None
        target.updated_at = utc_now()
        await self.session.commit()

        await _queue(dispatch_dns_lookups, [str(target.id)])

        return EnrichmentRefreshResponse(
            target_id=target.id,
            enrichment_type=EnrichmentKind.DNS,
            status="queued",
            message=f"DNS lookup queued for {target.target_value}",
        )

    async def refresh_target_whois(
        self, target_id: str, *, access: ProjectSet
    ) -> EnrichmentRefreshResponse:
        target = await self._get_target_or_404(target_id, access)

        target.whois_status = TaskStatus.PENDING
        target.whois_error = None
        target.updated_at = utc_now()
        await self.session.commit()

        await _queue(
            functools.partial(dispatch_whois_lookups, force=True), [str(target.id)]
        )

        return EnrichmentRefreshResponse(
            target_id=target.id,
            enrichment_type=EnrichmentKind.WHOIS,
            status="queued",
            message=f"WHOIS lookup queued for {target.target_value}",
        )

    async def refresh_target_infostealer(
        self, target_id: str, *, access: ProjectSet
    ) -> EnrichmentRefreshResponse:
        target = await self._get_target_or_404(target_id, access)

        if target.target_type not in HOSTNAME_TARGET_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_detail(
                    ["path", "target_id"],
                    "Infostealer lookup applies to domain and URL targets only.",
                ),
            )

        target.infostealer_status = TaskStatus.PENDING
        target.infostealer_error = None
        target.updated_at = utc_now()
        await self.session.commit()

        await _queue(dispatch_infostealer_lookups, [str(target.id)])

        return EnrichmentRefreshResponse(
            target_id=target.id,
            enrichment_type=EnrichmentKind.INFOSTEALER,
            status="queued",
            message=f"Infostealer lookup queued for {target.target_value}",
        )

    async def refresh_target_mobile_apps(
        self, target_id: str, *, access: ProjectSet
    ) -> EnrichmentRefreshResponse:
        target = await self._get_target_or_404(target_id, access)

        if target.target_type not in HOSTNAME_TARGET_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_detail(
                    ["path", "target_id"],
                    "Mobile app lookup applies to domain and URL targets only.",
                ),
            )

        target.mobile_apps_status = TaskStatus.PENDING
        target.mobile_apps_error = None
        target.updated_at = utc_now()
        await self.session.commit()

        await _queue(dispatch_mobile_app_lookups, [str(target.id)])

        return EnrichmentRefreshResponse(
            target_id=target.id,
            enrichment_type=EnrichmentKind.MOBILE_APPS,
            status="queued",
            message=f"Mobile app lookup queued for {target.target_value}",
        )

    async def refresh_target_bgp(
        self, target_id: str, *, access: ProjectSet
    ) -> EnrichmentRefreshResponse:
        target = await self._get_target_or_404(target_id, access)

        if target.target_type not in NETWORK_TARGET_TYPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=validation_detail(
                    ["path", "target_id"],
                    "BGP enrichment applies to IP, IP range and ASN targets only.",
                ),
            )

        target.bgp_status = TaskStatus.PENDING
        target.updated_at = utc_now()
        await self.session.commit()

        await _queue(dispatch_ripestat_enrichment, [str(target.id)])

        return EnrichmentRefreshResponse(
            target_id=target.id,
            enrichment_type=EnrichmentKind.BGP,
            status="queued",
            message=f"BGP enrichment queued for {target.target_value}",
        )

    async def _get_target_or_404(self, target_id: str, access: ProjectSet) -> Target:
        """The target when its project is open to the access, else the 404 an unknown id gets."""
        try:
            UUID(target_id)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid target ID.",
            ) from e
        result = await self.session.execute(
            select(Target).where(Target.id == target_id)
        )
        target = result.scalar_one_or_none()
        if target is None or not may_open(access, target.project_id):
            raise not_found(noun="Target")
        return target

    async def _bulk_targets(
        self, target_ids: list[UUID], access: ProjectSet
    ) -> list[Target]:
        """Every named target, or the 404 when one is unknown or outside the access."""
        wanted = set(target_ids)
        rows = await self.session.execute(select(Target).where(Target.id.in_(wanted)))
        targets = list(rows.scalars().all())
        if len(targets) != len(wanted) or not all(
            may_open(access, t.project_id) for t in targets
        ):
            raise not_found(noun="Target")
        return targets

    async def _check_duplicate_target(self, target_value: str, project_id: str) -> None:
        existing_target = await self.session.execute(
            select(Target).where(
                Target.target_value == target_value,
                Target.project_id == project_id,
            )
        )

        if existing_target.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target exists in this project.",
            )

    async def _get_or_create_organizations(
        self, org_names: list[str], project_id: str, user_id: str
    ) -> list[Organization]:
        organizations = []
        for org_name in org_names:
            org = await get_or_create_organization(
                org_name, project_id, user_id, self.session
            )
            organizations.append(org)
        return organizations

    async def _get_or_create_tags(
        self, tag_names: list[str], project_id: str, user_id: str
    ) -> list[Tag]:
        tags = []
        for tag_name in tag_names:
            tag = await get_or_create_tag(tag_name, project_id, user_id, self.session)
            tags.append(tag)
        return tags

    async def _process_import_item(
        self,
        item: TargetImportItem,
        project_id: str,
        user_id: str,
        existing_target_values: dict[str, UUID],
        seen_in_batch: set[str],
        shared_organizations: list[Organization] | None = None,
        shared_tags: list[Tag] | None = None,
    ) -> "BulkTargetResult":
        target_value = normalize_target_value(item.target_value)
        rejected = _rejected(
            target_value, seen_in_batch, existing_target_values, item.display_name
        )
        if rejected is not None:
            return rejected
        target_type = validate_target(target_value)

        organizations = list(shared_organizations or [])
        for org_name in item.organizations:
            if org_name.strip():
                org = await get_or_create_organization(
                    org_name.strip(), project_id, user_id, self.session
                )
                organizations.append(org)

        tags = list(shared_tags or [])
        for tag_name in item.tags:
            if tag_name.strip():
                tag = await get_or_create_tag(
                    tag_name.strip(), project_id, user_id, self.session
                )
                tags.append(tag)

        organizations = _unique_by_id(organizations)
        tags = _unique_by_id(tags)

        target = Target(
            target_value=target_value,
            target_type=target_type,
            display_name=item.display_name or None,
            project_id=project_id,
            created_by=user_id,
            organizations=organizations,
            tags=tags,
        )
        self.session.add(target)

        seen_in_batch.add(target_value)
        existing_target_values[target_value] = target.id

        return BulkTargetResult(
            import_result=TargetImportResult(
                target_value=target_value,
                success=True,
                target_type=target_type,
                target_id=target.id,
            ),
            target=target,
        )

    def _to_target_read(
        self, target: Target, seed_count: int | None = None
    ) -> TargetRead:
        whois = None
        if target.whois_record:
            whois = WhoisRecordSummary(
                id=target.whois_record.id,
                query_value=target.whois_record.query_value,
                lookup_type=target.whois_record.lookup_type,
                name=target.whois_record.name,
                registrant_name=target.whois_record.registrant_name,
                registrant_email=target.whois_record.registrant_email,
                registrar_name=target.whois_record.registrar_name,
                nameservers=target.whois_record.nameservers,
                country=target.whois_record.country,
                network_cidr=target.whois_record.network_cidr,
                registration_date=target.whois_record.registration_date,
                expiration_date=target.whois_record.expiration_date,
                queried_at=target.whois_record.queried_at,
            )

        dns = None
        if target.dns_lookup:
            dns = DnsxService.to_lookup_summary(target.dns_lookup)
        organizations, tags = _org_tags(target)

        return TargetRead(
            **target.model_dump(
                exclude={
                    "organizations",
                    "tags",
                    "whois_record_id",
                    "whois_record",
                    "bgp_summary",
                }
            ),
            whois_record_id=target.whois_record_id,
            whois=whois,
            bgp=_bgp_summary(target.bgp_summary),
            dns=dns,
            organizations=organizations,
            tags=tags,
            seed_count=seed_count,
        )

    def _to_dns_lookup_read(self, lookup: DnsLookup) -> DnsLookupRead:
        record_counts: dict[str, int] = {}
        records: list[DnsRecordRead] = []

        if lookup.records:
            counts = Counter(r.record_type.value for r in lookup.records)
            record_counts = dict(counts)
            records = [
                DnsRecordRead(
                    id=r.id,
                    record_type=r.record_type,
                    value=r.value,
                    priority=r.priority,
                    weight=r.weight,
                    port=r.port,
                    soa_email=r.soa_email,
                    soa_serial=r.soa_serial,
                    caa_tag=r.caa_tag,
                    caa_flag=r.caa_flag,
                )
                for r in lookup.records
            ]

        return DnsLookupRead(
            id=lookup.id,
            host=lookup.host,
            status_code=lookup.status_code,
            cdn=lookup.cdn,
            cdn_name=lookup.cdn_name,
            queried_at=lookup.queried_at,
            record_counts=record_counts,
            records=records,
        )

    async def _as_overview(self, asn: int) -> ASOverviewDetail | None:
        overview = (
            await self.session.execute(
                select(RIPEStatASOverview).where(RIPEStatASOverview.asn == asn)
            )
        ).scalar_one_or_none()
        if overview is None:
            return None
        return ASOverviewDetail(
            asn=overview.asn,
            holder=overview.holder,
            rir=overview.rir,
            announced=overview.announced,
            block_name=overview.block_name,
            block_resource=overview.block_resource,
        )

    async def _abuse_contacts(self, resource: str) -> list[AbuseContactDetail]:
        rows = await self.session.execute(
            select(RIPEStatAbuseContact).where(
                RIPEStatAbuseContact.resource == resource
            )
        )
        return [
            AbuseContactDetail(
                resource=a.resource, abuse_email=a.abuse_email, rir=a.rir
            )
            for a in rows.scalars().all()
        ]

    async def _build_bgp_detail(self, target: Target) -> TargetBgpDetailResponse:
        response = TargetBgpDetailResponse(
            target_id=target.id,
            target_type=target.target_type,
            status=target.bgp_status,
            summary=_bgp_summary(target.bgp_summary),
        )

        if target.target_type not in NETWORK_TARGET_TYPES:
            return response

        if target.target_type == TargetType.ASN:
            asn_number = extract_asn_number(target.target_value)

            response.as_overview = await self._as_overview(asn_number)

            prefixes_result = await self.session.execute(
                select(RIPEStatAnnouncedPrefix).where(
                    RIPEStatAnnouncedPrefix.asn == asn_number
                )
            )
            response.announced_prefixes = [
                AnnouncedPrefixDetail(
                    prefix=p.prefix,
                    ip_version=p.ip_version,
                    first_seen=p.first_seen,
                    last_seen=p.last_seen,
                )
                for p in prefixes_result.scalars().all()
            ]

            neighbours_result = await self.session.execute(
                select(RIPEStatASNNeighbour).where(
                    RIPEStatASNNeighbour.asn == asn_number
                )
            )
            response.neighbours = [
                ASNNeighbourDetail(
                    neighbour_asn=n.neighbour_asn,
                    relationship=n.relationship,
                    power=n.power,
                )
                for n in neighbours_result.scalars().all()
            ]

            response.abuse_contacts = await self._abuse_contacts(f"AS{asn_number}")

        elif target.target_type == TargetType.IP:
            ip = target.target_value.strip()

            net_result = await self.session.execute(
                select(RIPEStatNetworkInfo).where(RIPEStatNetworkInfo.ip == ip)
            )
            net_rows = net_result.scalars().all()
            response.network_info = [
                NetworkInfoDetail(ip=n.ip, prefix=n.prefix, asn=n.asn) for n in net_rows
            ]

            if net_rows and net_rows[0].asn:
                response.as_overview = await self._as_overview(net_rows[0].asn)

            response.abuse_contacts = await self._abuse_contacts(ip)

        elif target.target_type == TargetType.IP_RANGE:
            prefix = target.target_value.strip()

            po_result = await self.session.execute(
                select(RIPEStatPrefixOverview).where(
                    RIPEStatPrefixOverview.prefix == prefix
                )
            )
            po_rows = po_result.scalars().all()
            response.prefix_overview = [
                PrefixOverviewDetail(
                    prefix=p.prefix,
                    asn=p.asn,
                    holder=p.holder,
                    is_announced=p.is_announced,
                )
                for p in po_rows
            ]

            if po_rows and po_rows[0].asn:
                response.as_overview = await self._as_overview(po_rows[0].asn)

            rp_result = await self.session.execute(
                select(RIPEStatRelatedPrefix).where(
                    RIPEStatRelatedPrefix.prefix == prefix
                )
            )
            response.related_prefixes = [
                RelatedPrefixDetail(
                    related_prefix=r.related_prefix,
                    relationship=r.relationship,
                    origin_asn=r.origin_asn,
                )
                for r in rp_result.scalars().all()
            ]

            response.abuse_contacts = await self._abuse_contacts(prefix)

        return response

    async def _attach_connectors(self, project_id: UUID) -> None:
        from app.services.connector import ConnectorService  # noqa: PLC0415

        await ConnectorService(self.session).attach_project(project_id)

    def _dispatch_post_target_creation(self, targets: list[Target]) -> None:
        if not targets:
            return
        all_ids = [str(t.id) for t in targets]
        try:
            dispatch_whois_lookups(all_ids)
            dispatch_dns_lookups(
                [str(t.id) for t in targets if t.target_type in HOSTNAME_TARGET_TYPES]
            )
            dispatch_ripestat_enrichment(
                [str(t.id) for t in targets if t.target_type in NETWORK_TARGET_TYPES]
            )
            dispatch_infostealer_lookups(all_ids)
            dispatch_mobile_app_lookups(all_ids)
        except Exception:
            logger.warning("Enrichment dispatch failed", exc_info=True)
