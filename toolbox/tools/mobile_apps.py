"""Mobile apps a domain's association files declare, from Apple and Google."""

from __future__ import annotations

from pydantic import Field, field_validator

from shared.definitions.domains import registrable_domain
from shared.definitions.mobile_apps import (
    BUILD_LABELS,
    NO_ANSWER,
    PLATFORM_LABELS,
    RATE_LIMITED,
    SOURCE_LABELS,
    SOURCE_PLATFORM,
    TOOL_STORE_BUDGET,
    Build,
    ascii_host,
    hosts_for,
)
from shared.definitions.toolbox import (
    MAX_INPUT_LENGTH,
    Tone,
    ToolExecution,
    ToolGroup,
)
from shared.utils.validation import normalize_domain
from toolbox.base import (
    Tool,
    ToolContext,
    ToolError,
    ToolInput,
    ToolOutcome,
    cell,
    glyph,
    hero,
    mark,
    metric,
    note,
    table,
)
from toolbox.pivot import target_pivot_sync
from tools.applinks.client import AppLinksClient
from tools.applinks.fold import FoldedApp, by_reach, fold, ordered_grants
from tools.applinks.models import AppLinksReport
from tools.applinks.stores import StoreClient, StoreListing, listings

MAX_LISTED = 500


class Input(ToolInput):
    domain: str = Field(
        ...,
        min_length=1,
        max_length=MAX_INPUT_LENGTH,
        title="Domain",
        description="example.com",
    )

    @field_validator("domain")
    @classmethod
    def _domain(cls, value: str) -> str:
        host = ascii_host(normalize_domain(value))
        if host is None:
            msg = f"{value} is not a domain name."
            raise ValueError(msg)
        return host


class MobileApps(Tool):
    name = "mobile_apps"
    title = "Mobile apps"
    description = "iOS and Android apps a domain declares."
    group = ToolGroup.DISCOVERY.value
    icon = "smartphone"
    execution = ToolExecution.QUEUED.value
    order = 50
    value_field = "domain"
    command = "apps"
    placeholder = "example.com"
    examples = ("example.com",)
    Input = Input

    def run(self, ctx: ToolContext, args: Input) -> ToolOutcome:
        hosts = hosts_for(args.domain, registrable_domain(args.domain) == args.domain)
        with AppLinksClient() as client:
            report = client.collect(hosts)
        if not report.answered:
            raise ToolError(RATE_LIMITED if report.rate_limited else NO_ANSWER)

        apps = fold(report.apps)
        with StoreClient() as stores:
            listed = listings(
                stores,
                [(app.platform, app.app_id) for app in apps],
                budget=TOOL_STORE_BUDGET,
            )
        staged = sum(1 for app in apps if app.build != Build.PRODUCTION.value)
        blocks = [
            hero(
                args.domain,
                sub=f"{_count(len(apps))} from {report.answered} of "
                f"{len(report.hosts)} hosts",
                identity=glyph("smartphone"),
                metric=metric(
                    f"{staged:,}",
                    "Not production",
                    tone=Tone.WARNING.value if staged else Tone.MUTED.value,
                ),
                marks=[_source_mark(source, report, apps) for source in SOURCE_LABELS],
            ),
            table(
                ["App ID", "Name", "Platform", "Build"],
                [
                    _row(app, listed.get((app.platform, app.app_id)))
                    for app in apps[:MAX_LISTED]
                ],
                title="Apps",
                empty="No mobile apps",
                total=len(apps),
            ),
        ]
        if len(apps) > MAX_LISTED:
            blocks.append(note(f"First {MAX_LISTED} of {len(apps):,} shown."))

        return ToolOutcome(
            summary=f"{_count(len(apps))} · {staged:,} not production",
            blocks=blocks,
            pivot=target_pivot_sync(ctx, args.domain),
            raw={
                "domain": args.domain,
                "hosts": report.hosts,
                "apps": [
                    _raw(app, listed.get((app.platform, app.app_id))) for app in apps
                ],
            },
        )


def _count(total: int) -> str:
    return f"{total:,} app{'s' if total != 1 else ''}"


def _raw(app: FoldedApp, listing: StoreListing | None) -> dict:
    return {
        "platform": app.platform,
        "identifier": app.identifier,
        "build": app.build,
        "name": listing.name if listing else None,
        "store_url": listing.url if listing else None,
        "grants": ordered_grants(app.grants),
        "hosts": sorted(app.hosts, key=by_reach),
    }


def _row(app: FoldedApp, listing: StoreListing | None) -> list:
    staged = app.build != Build.PRODUCTION.value
    return [
        cell(app.identifier, mono=True, href=listing.url if listing else None),
        cell(listing.name if listing and listing.name else ""),
        cell(PLATFORM_LABELS.get(app.platform, app.platform)),
        cell(
            BUILD_LABELS.get(app.build, app.build),
            tone=Tone.WARNING.value if staged else Tone.MUTED.value,
        ),
    ]


def _source_mark(source: str, report: AppLinksReport, apps: list[FoldedApp]):
    platform = SOURCE_PLATFORM[source]
    found = sum(1 for app in apps if app.platform == platform)
    unsettled = len(report.unsettled.get(platform, ()))
    if found:
        tone, text = Tone.SUCCESS.value, _count(found)
    elif unsettled:
        tone, text = Tone.WARNING.value, f"{unsettled} hosts not fetched"
    else:
        tone, text = Tone.MUTED.value, _count(0)
    return mark(SOURCE_LABELS[source], tone=tone, note=text)
