"""Which features each route needs: every route the app serves, pinned."""

from __future__ import annotations

import pytest
from fastapi import APIRouter, Depends

from app.api.access import (
    optional_project_param,
    optional_project_slug_param,
    project_id_param,
    project_slug_param,
)
from app.api.deps import CurrentUser, route_facts
from app.api.features import FeatureGate
from app.api.result_gates import secrets_masked
from app.config import API_V1_PREFIX
from app.main import app
from shared.definitions.features import Feature
from tests.api.route_table import calls, routes

pytestmark = pytest.mark.api

# ---------- the pinned classification ----------

SCANS = """
POST /connectors/{connector_id}/scan
POST /endpoints/verify
POST /scans/batch
POST /scans/cancel-all
POST /scans/rescan
POST /scans/{id}/cancel
POST /scans/{id}/pause
POST /scans/{id}/resume
POST /schedules/{id}/run-now
"""

SCAN_SETUP = """
POST /contexts
DELETE /contexts/{id}
PATCH /contexts/{id}
POST /contexts/{id}/duplicate
POST /engines
POST /engines/import
DELETE /engines/{id}
PATCH /engines/{id}
POST /engines/{id}/duplicate
POST /schedules
DELETE /schedules/{id}
PATCH /schedules/{id}
POST /schedules/{id}/pause
POST /schedules/{id}/resume
"""

TRIPWIRES = """
POST /tripwires
DELETE /tripwires/{tripwire_id}
PATCH /tripwires/{tripwire_id}
"""

TARGETS = """
POST /connectors/{connector_id}/discovered/add
POST /organizations
PATCH /organizations/{organization_id}
POST /scan-tags/assign
POST /tags
PATCH /tags/{tag_id}
POST /targets
POST /targets/bulk
POST /targets/enrich/bulk
POST /targets/import/csv
POST /targets/import/json
POST /targets/organizations/bulk
POST /targets/tags/bulk
PATCH /targets/{target_id}
POST /targets/{target_id}/bgp/refresh
POST /targets/{target_id}/dns/refresh
POST /targets/{target_id}/infostealer/refresh
POST /targets/{target_id}/mobile-apps/refresh
PUT /targets/{target_id}/seeds
POST /targets/{target_id}/whois/refresh
"""

TRIAGE = """
PATCH /cloud-storage/triage
POST /connectors/{connector_id}/candidates/state
POST /connectors/{connector_id}/discovered/dismiss
POST /interest/dismiss
POST /interest/dismiss/bulk
DELETE /interest/dismissals/{dismissal_id}
POST /interest/rules
DELETE /interest/rules/{rule_id}
PATCH /interest/rules/{rule_id}
PATCH /lookalikes/triage
POST /dashboard/reviews/{finding_id}
POST /notes
DELETE /notes/{note_id}
PATCH /notes/{note_id}
PATCH /targets/estate/triage
POST /vulnerabilities/triage/bulk
PATCH /vulnerabilities/triage/{fingerprint}
"""

DELETION = """
DELETE /organizations/{organization_id}
DELETE /scans/{id}
POST /surface/delete
DELETE /tags/{tag_id}
DELETE /targets/{target_id}
DELETE /targets/{target_id}/seeds/{seed_id}
"""

REPORTING = """
GET /exports
POST /exports
DELETE /exports/{export_id}
GET /exports/{export_id}
GET /exports/{export_id}/download
POST /exports/{export_id}/rerun
POST /reports
POST /reports/estimate
GET /reports/templates
POST /reports/templates
DELETE /reports/templates/{template_id}
PATCH /reports/templates/{template_id}
DELETE /reports/{report_id}
GET /reports/{report_id}/download
GET /reports/{report_id}/preview
POST /reports/{report_id}/retry
"""

ISSUES = """
POST /issue-trackers/issues
POST /issue-trackers/issues/plan
DELETE /issue-trackers/issues/{issue_id}
POST /issue-trackers/issues/{issue_id}/retry
"""

BURP = """
POST /connectors/{connector_id}/handoff
"""

AI = """
POST /ask/estate/threads
DELETE /ask/estate/threads/{thread_id}
PUT /ask/estate/threads/{thread_id}/blocks/{block_id}/query
POST /ask/estate/threads/{thread_id}/messages
DELETE /ask/threads
POST /ask/threads
DELETE /ask/threads/{thread_id}
POST /ask/threads/{thread_id}/messages
POST /interest/scan/{scan_id}/judge
POST /interest/scan/{scan_id}/suggestions
GET /investigate/brief
POST /investigate/decline
POST /investigate/run
"""

AI_AND_SCAN_SETUP = """
POST /ask/engine
"""

AI_AND_SCANS = """
POST /investigate/approve
"""

TOOLBOX = """
POST /toolbox/run
GET /tools/viewdns/reverse-ip/{host}
GET /tools/viewdns/reverse-ns/{nameserver}
GET /tools/viewdns/reverse-whois
POST /tools/whois/records/{record_id}/refresh
"""

BOUNTY_HUB = """
GET /bounty-programs
GET /bounty-programs/events
POST /bounty-programs/events/seen
GET /bounty-programs/settings
PUT /bounty-programs/settings
GET /bounty-programs/status
POST /bounty-programs/sync
POST /bounty-programs/sync-feed
GET /bounty-programs/vocabulary
GET /bounty-programs/watches
GET /bounty-programs/watches/stream
POST /bounty-programs/watches/validate-query
DELETE /bounty-programs/watches/{watch_id}
GET /bounty-programs/watches/{watch_id}
GET /bounty-programs/watches/{watch_id}/events
GET /bounty-programs/watches/{watch_id}/hosts
GET /bounty-programs/watches/{watch_id}/hosts/counts
POST /bounty-programs/watches/{watch_id}/hosts/{host_id}/mute
POST /bounty-programs/watches/{watch_id}/seen
GET /bounty-programs/{platform}/{handle}
POST /bounty-programs/{platform}/{handle}/sync
GET /bounty-programs/{platform}/{handle}/watch/preview
GET /bounty-reports/{platform}
GET /bounty-reports/{platform}/counts
GET /bounty-reports/{platform}/programs
GET /bounty-reports/{platform}/summary
POST /bounty-reports/{platform}/sync
GET /dashboard/programs
GET /targets/{target_id}/programs
"""

BOUNTY_HUB_IMPORT = """
POST /bounty-programs/{platform}/{handle}/import
"""

BOUNTY_HUB_WATCH = """
PATCH /bounty-programs/watches/{watch_id}
POST /bounty-programs/{platform}/{handle}/watch
"""

API_ACCESS = """
POST /access-keys
"""

# no feature gate
OPEN = """
GET /
GET /about
GET /access-keys
DELETE /access-keys/{key_id}
GET /activity
DELETE /ai/cache
GET /ai/calls
GET /ai/catalog
GET /ai/connections
POST /ai/connections
DELETE /ai/connections/{connection_id}
PATCH /ai/connections/{connection_id}
POST /ai/connections/{connection_id}/test
POST /ai/connections/{connection_id}/use
POST /ai/models
PATCH /ai/settings
GET /ai/status
POST /ai/test
GET /api-keys
POST /api-keys
GET /api-keys/providers
DELETE /api-keys/{key_id}
PATCH /api-keys/{key_id}
GET /api-keys/{key_id}/reveal
POST /api-keys/{key_id}/test
GET /ask/brief/software
GET /ask/brief/web-asset
GET /ask/brief/{vulnerability_id}
GET /ask/estate/scans
GET /ask/estate/starters
GET /ask/estate/status
GET /ask/estate/threads
GET /ask/estate/threads/{thread_id}
GET /ask/estate/threads/{thread_id}/blocks
GET /ask/estate/threads/{thread_id}/blocks/{block_id}
GET /ask/threads
GET /ask/threads/{thread_id}
POST /auth/2fa/disable
POST /auth/2fa/login
POST /auth/2fa/setup
GET /auth/2fa/status
POST /auth/2fa/verify
POST /auth/change-password
POST /auth/change-username
POST /auth/login
POST /auth/logout
GET /auth/me
POST /auth/refresh
GET /cloud-storage
GET /cloud-storage/target/{target_id}
GET /connectors
POST /connectors
GET /connectors/actions
GET /connectors/catalog
GET /connectors/client/{kind}
POST /connectors/findings
GET /connectors/host
POST /connectors/ingest
GET /connectors/notices
GET /connectors/scope
GET /connectors/targets
DELETE /connectors/{connector_id}
PATCH /connectors/{connector_id}
GET /connectors/{connector_id}/candidates
GET /connectors/{connector_id}/discovered
POST /connectors/{connector_id}/rotate
GET /contexts
GET /contexts/{id}
GET /cves
GET /cves/{cve}
GET /dashboard/activity
GET /dashboard/discovery
GET /dashboard/evidence
GET /dashboard/queue
GET /dashboard/reviews
GET /dashboard/overview
GET /dashboard/readiness
GET /dashboard/surface-risk
GET /dashboard/window
GET /datasets
POST /datasets/{kind}/sync
GET /domain-posture
GET /domain-posture/project
GET /domain-posture/target/{target_id}
GET /endpoints/coverage
GET /endpoints/facets
POST /endpoints/gone
GET /endpoints/host
POST /endpoints/search
POST /endpoints/search/counts
POST /endpoints/search/groups
POST /endpoints/search/leads
POST /endpoints/search/tabs
GET /endpoints/structure
GET /endpoints/summary
POST /endpoints/tree
POST /endpoints/tree/hosts
POST /endpoints/tree/leaves
GET /endpoints/{endpoint_id}
GET /engines
GET /engines/catalog
POST /engines/preview
GET /engines/{id}
GET /engines/{id}/export
GET /events/stream
GET /health/health
GET /health/queues
GET /http-assets/{asset_id}
GET /instance-settings
PATCH /instance-settings
GET /interest/catalog
GET /interest/dismissals
POST /interest/project
GET /interest/rules
POST /interest/rules/preview
POST /interest/scan/{scan_id}
GET /ips/facets
POST /ips/search
POST /ips/search/counts
POST /ips/search/groups
POST /ips/search/leads
POST /ips/search/tabs
GET /issue-trackers
POST /issue-trackers
GET /issue-trackers/issues
POST /issue-trackers/issues/{issue_id}/refresh
GET /issue-trackers/routes
PUT /issue-trackers/routes
DELETE /issue-trackers/routes/{route_id}
POST /issue-trackers/test
DELETE /issue-trackers/{tracker_id}
PATCH /issue-trackers/{tracker_id}
GET /issue-trackers/{tracker_id}/destinations
GET /issue-trackers/{tracker_id}/issue-types
POST /issue-trackers/{tracker_id}/test
GET /lookalikes
GET /lookalikes/target/{target_id}
POST /mcp
POST /mcp/
GET /mcp/calls
PATCH /mcp/settings
GET /mcp/status
GET /mcp/tokens
POST /mcp/tokens
DELETE /mcp/tokens/{token_id}
PATCH /mcp/tokens/{token_id}
POST /mcp/tokens/{token_id}/revoke
GET /mcp/tools
GET /media/screenshot
GET /notes
GET /notes/facets
GET /notes/tags
GET /notes/{note_id}
GET /notification-channels
POST /notification-channels
POST /notification-channels/test
DELETE /notification-channels/{id}
PATCH /notification-channels/{id}
POST /notification-channels/{id}/test
DELETE /notifications
GET /notifications
POST /notifications/read-all
GET /notifications/stats
DELETE /notifications/{notification_id}
PATCH /notifications/{notification_id}/read
GET /oast
PATCH /oast
POST /oast/reset
POST /oast/test
GET /onboarding/ai
PUT /onboarding/ai
POST /onboarding/complete
PATCH /onboarding/progress
GET /onboarding/status
GET /organizations
GET /ports/ai
GET /ports/exposure
GET /ports/facets
GET /ports/origins
POST /ports/search
POST /ports/search/counts
POST /ports/search/groups
POST /ports/search/leads
POST /ports/search/tabs
POST /ports/timeline
GET /projects
POST /projects
PATCH /projects/{project_id}
GET /proxies
POST /proxies
DELETE /proxies/{id}
PATCH /proxies/{id}
POST /proxies/{id}/set-default
POST /proxies/{id}/test
GET /reference
GET /remote-control/channels/{channel}/calls
GET /remote-control/channels/{channel}/chats
DELETE /remote-control/channels/{channel}/chats/{chat_id}
PATCH /remote-control/channels/{channel}/chats/{chat_id}
POST /remote-control/channels/{channel}/chats/{chat_id}/revoke
GET /remote-control/channels/{channel}/commands
POST /remote-control/channels/{channel}/connect
POST /remote-control/channels/{channel}/disconnect
GET /remote-control/channels/{channel}/pending
POST /remote-control/channels/{channel}/pending/{code}/approve
POST /remote-control/channels/{channel}/pending/{code}/block
PATCH /remote-control/channels/{channel}/settings
GET /remote-control/channels/{channel}/status
GET /reports
GET /reports/catalog
GET /reports/defaults
PUT /reports/defaults
POST /reports/fonts
DELETE /reports/fonts/{slug}
POST /reports/themes
DELETE /reports/themes/{slug}
GET /reports/themes/{slug}/source
GET /reports/{report_id}
GET /scan-tags
GET /scans
GET /scans/compare
GET /scans/compare/diff
GET /scans/compare/rows
GET /scans/daily
GET /scans/latest
POST /scans/preview
POST /scans/rescan/preview
GET /scans/rescan/schema
GET /scans/stats
GET /scans/trends
GET /scans/{id}
GET /scans/{id}/activities
GET /scans/{id}/commands
GET /scans/{id}/commands/{command_id}
GET /scans/{id}/comparable
GET /scans/{scan_id}/rechecks
GET /schedules
GET /secrets/coverage
GET /secrets/facets
POST /secrets/search
POST /secrets/search/counts
POST /secrets/search/groups
GET /secrets/{secret_id}
GET /software/coverage
GET /software/facets
POST /software/search
POST /software/search/counts
GET /subdomains/correlation
GET /subdomains/correlation-graph
GET /subdomains/facets
GET /subdomains/hosting
GET /subdomains/hygiene
GET /subdomains/insights
GET /subdomains/posture
POST /subdomains/search
POST /subdomains/search/counts
POST /subdomains/search/groups
POST /subdomains/search/leads
POST /subdomains/search/renders
POST /subdomains/search/tabs
GET /subdomains/tech
POST /subdomains/timeline
POST /subdomains/timeline/renders
GET /surface/overview
GET /surface/schemas
GET /tags
GET /targets
GET /targets/counts
GET /targets/estate
GET /targets/ids
GET /targets/search
GET /targets/stats
POST /targets/validate
POST /targets/validate/batch
GET /targets/{target_id}
POST /targets/{target_id}/assets
GET /targets/{target_id}/bgp
GET /targets/{target_id}/detail
GET /targets/{target_id}/dns
GET /targets/{target_id}/estate
GET /targets/{target_id}/infostealer
GET /targets/{target_id}/mobile-apps
GET /targets/{target_id}/relations
GET /targets/{target_id}/seeds
GET /targets/{target_id}/summary
PUT /threat-intel/auto-sync
GET /threat-intel/changes
GET /threat-intel/finding/{vulnerability_id}
GET /threat-intel/signal/{kind}
GET /threat-intel/status
POST /threat-intel/sync
GET /toolbox/catalog
DELETE /toolbox/runs
GET /toolbox/runs
GET /toolbox/runs/{run_id}
POST /tools/viewdns/cached-counts
GET /tools/whois/correlations/nameserver
GET /tools/whois/correlations/network
GET /tools/whois/correlations/registrant
GET /tools/whois/correlations/registrar
GET /tools/whois/correlations/target/{target_id}
GET /tools/whois/correlations/targets
GET /tools/whois/records/{record_id}
GET /tripwires
POST /tripwires/backtest
GET /tripwires/catalog
POST /tripwires/daily/preview
POST /tripwires/preview
GET /tripwires/runs/{run_id}
GET /tripwires/{tripwire_id}/runs
GET /tripwires/{tripwire_id}/runs/counts
GET /updates
POST /updates/check
GET /users
POST /users
DELETE /users/{user_id}
PATCH /users/{user_id}
GET /users/{user_id}/access-keys
DELETE /users/{user_id}/access-keys/{key_id}
PUT /users/{user_id}/projects
GET /users/{user_id}/summary
POST /vuln-templates/search
POST /vuln-templates/seen
POST /vuln-templates/selection
GET /vuln-templates/stats
POST /vuln-templates/sync
POST /vuln-templates/upload
DELETE /vuln-templates/{template_id}
PATCH /vuln-templates/{template_id}
GET /vuln-templates/{template_id}/source
PUT /vuln-templates/{template_id}/source
GET /vulnerabilities/coverage
GET /vulnerabilities/facets
GET /vulnerabilities/overview
POST /vulnerabilities/search
POST /vulnerabilities/search/counts
POST /vulnerabilities/search/groups
POST /vulnerabilities/search/issues
POST /vulnerabilities/search/leads
POST /vulnerabilities/search/tabs
POST /vulnerabilities/timeline
GET /vulnerabilities/{vulnerability_id}
GET /whats-new
POST /whats-new/seen
GET /whats-new/unseen
GET /whats-new/visual
GET /wordlists
POST /wordlists
DELETE /wordlists/{wordlist_id}
GET /wordlists/{wordlist_id}/preview
"""


BLOCKS: dict[tuple[Feature, ...], str] = {
    (Feature.SCANS,): SCANS,
    (Feature.SCAN_SETUP,): SCAN_SETUP,
    (Feature.TRIPWIRES,): TRIPWIRES,
    (Feature.TARGETS,): TARGETS,
    (Feature.TRIAGE,): TRIAGE,
    (Feature.DELETE,): DELETION,
    (Feature.REPORTING,): REPORTING,
    (Feature.ISSUES,): ISSUES,
    (Feature.BURP,): BURP,
    (Feature.AI,): AI,
    (Feature.AI, Feature.SCAN_SETUP): AI_AND_SCAN_SETUP,
    (Feature.AI, Feature.SCANS): AI_AND_SCANS,
    (Feature.TOOLBOX,): TOOLBOX,
    (Feature.BOUNTY_HUB,): BOUNTY_HUB,
    (Feature.BOUNTY_HUB, Feature.TARGETS): BOUNTY_HUB_IMPORT,
    (Feature.BOUNTY_HUB, Feature.SCANS, Feature.TARGETS): BOUNTY_HUB_WATCH,
    (Feature.API_ACCESS,): API_ACCESS,
    (): OPEN,
}

# routes that read a secret value and mask it for a caller without Secret values
MASKED = """
GET /exports/{export_id}/download
GET /http-assets/{asset_id}
GET /scans/compare
GET /scans/compare/diff
GET /scans/compare/rows
POST /secrets/search
POST /secrets/search/groups
GET /secrets/{secret_id}
POST /vulnerabilities/search
POST /vulnerabilities/timeline
GET /vulnerabilities/{vulnerability_id}
"""

# every write under these prefixes is Triage or Deletion, or a read sent as a POST
RESULT_PREFIXES = ("/cloud-storage", "/lookalikes", "/notes", "/secrets", "/surface")
READS_SENT_AS_POST = """
POST /secrets/search
POST /secrets/search/counts
POST /secrets/search/groups
"""


def _pinned() -> tuple[dict[tuple[str, str], frozenset[Feature]], list[str]]:
    pinned: dict[tuple[str, str], frozenset[Feature]] = {}
    twice: list[str] = []
    for features, block in BLOCKS.items():
        for line in block.strip().splitlines():
            method, path = line.split(" ", 1)
            if (method, path) in pinned:
                twice.append(line)
            pinned[(method, path)] = frozenset(features)
    return pinned, twice


PINNED, TWICE = _pinned()

PROJECT_DEPENDENCIES = frozenset(
    {
        project_id_param,
        project_slug_param,
        optional_project_param,
        optional_project_slug_param,
    }
)


def gates(dependant) -> frozenset[Feature]:
    return frozenset(
        feature
        for call in calls(dependant)
        if isinstance(call, FeatureGate)
        for feature in call.features
    )


def _served() -> dict[tuple[str, str], frozenset[Feature]]:
    found: dict[tuple[str, str], frozenset[Feature]] = {}
    for route in routes(app):
        if getattr(route, "dependant", None) is None:
            continue
        path = route_facts(route, API_V1_PREFIX).path
        for method in route.methods:
            found[(method, path)] = gates(route.dependant)
    return found


SERVED = _served()


def _names(features: frozenset[Feature]) -> str:
    return ", ".join(sorted(f.value for f in features)) or "none"


def unpinned(served: dict[tuple[str, str], frozenset[Feature]]) -> list[str]:
    return sorted(
        f"{m} {p} -> {_names(f)}"
        for (m, p), f in served.items()
        if (m, p) not in PINNED
    )


# ---------- the guard ----------


def test_every_served_route_is_pinned():
    loose = unpinned(SERVED)
    gone = sorted(f"{m} {p}" for (m, p) in PINNED if (m, p) not in SERVED)
    assert not loose, "pin these routes to their features:\n  " + "\n  ".join(loose)
    assert not gone, "these pinned routes are no longer served:\n  " + "\n  ".join(gone)


def test_no_route_is_pinned_twice():
    assert not TWICE


def test_the_gate_matches_the_pin():
    moved = sorted(
        f"{m} {p}: pinned {_names(PINNED[(m, p)])}, gated {_names(features)}"
        for (m, p), features in SERVED.items()
        if (m, p) in PINNED and PINNED[(m, p)] != features
    )
    assert not moved, "\n  ".join(moved)


def test_an_unpinned_route_fails():
    async def endpoint(_user: CurrentUser):
        return None

    probe = APIRouter()
    probe.add_api_route(
        "/unpinned",
        endpoint,
        methods=["POST"],
        dependencies=[Depends(FeatureGate(Feature.SCANS))],
    )
    served = {**SERVED}
    for route in probe.routes:
        served[("POST", route.path)] = gates(route.dependant)
    assert unpinned(served) == ["POST /unpinned -> scans"]


def test_every_gate_runs_after_the_project_check():
    early = []
    for route in routes(app):
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        order = [d.call for d in dependant.dependencies]
        project = [i for i, call in enumerate(order) if call in PROJECT_DEPENDENCIES]
        gate = [i for i, call in enumerate(order) if isinstance(call, FeatureGate)]
        if project and gate and min(gate) < min(project):
            early.append(route_facts(route, API_V1_PREFIX).path)
    assert not early, "a feature gate runs before the project check:\n  " + "\n  ".join(
        sorted(early)
    )


def _lines(block: str) -> list[tuple[str, str]]:
    return [tuple(line.split(" ", 1)) for line in block.strip().splitlines()]


def test_every_route_that_reads_a_secret_value_reads_the_mask():
    served = {
        (method, route_facts(route, API_V1_PREFIX).path): route
        for route in routes(app)
        if getattr(route, "dependant", None) is not None
        for method in route.methods
    }
    gone = sorted(f"{m} {p}" for m, p in _lines(MASKED) if (m, p) not in served)
    unmasked = sorted(
        f"{m} {p}"
        for m, p in _lines(MASKED)
        if (m, p) in served and secrets_masked not in calls(served[(m, p)].dependant)
    )
    assert not gone, "these masked routes are no longer served:\n  " + "\n  ".join(gone)
    assert not unmasked, "\n  ".join(unmasked)


def test_every_result_write_is_triage_or_deletion():
    reads = set(_lines(READS_SENT_AS_POST))
    loose = sorted(
        f"{m} {p}"
        for (m, p), features in PINNED.items()
        if m != "GET"
        and p.startswith(RESULT_PREFIXES)
        and not features & {Feature.TRIAGE, Feature.DELETE}
        and (m, p) not in reads
    )
    assert not loose, "classify these routes:\n  " + "\n  ".join(loose)
