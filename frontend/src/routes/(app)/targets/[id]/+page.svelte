<script lang="ts">
	import { packedSpans } from '$lib/utilities/bento';
	import { pageTitle } from '$lib/utilities/page-title';
	import { requestPool } from '$lib/utilities/request-pool';
	import { page } from '$app/state';
	import { goto, replaceState } from '$app/navigation';
	import { browser } from '$app/environment';
	import { onDestroy, untrack } from 'svelte';
	import { SvelteSet, SvelteURLSearchParams } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import SearchX from '@lucide/svelte/icons/search-x';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
	import FileText from '@lucide/svelte/icons/file-text';
	import Router from '@lucide/svelte/icons/router';
	import StickyNote from '@lucide/svelte/icons/sticky-note';
	import NotePanel from '$lib/components/notes/note-panel.svelte';
	import Network from '@lucide/svelte/icons/network';
	import KeyRound from '@lucide/svelte/icons/key-round';

	import { targetsApi } from '$lib/api/targets';
	import type { ProgramMatch } from '$lib/types/relations';
	import type { TargetEstate } from '$lib/types/estate';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { Capability } from '$lib/config/capabilities';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { scansApi } from '$lib/api/scans';
	import { subdomainsApi } from '$lib/api/subdomains';
	import { domainPostureApi } from '$lib/api/domain-posture';
	import { ipsApi, servicesApi, softwareApi } from '$lib/api/scan-results';
	import { vulnerabilitiesApi } from '$lib/api/vulnerabilities';
	import { interestApi } from '$lib/api/interest';
	import { usersApi } from '$lib/api/users';
	import { auth } from '$lib/stores/auth.svelte';
	import { recent } from '$lib/stores/recent.svelte';
	import { breadcrumbStore } from '$lib/stores/breadcrumbs.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { targetsStore } from '$lib/stores/targets.svelte';
	import { scansStore } from '$lib/stores/scans.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { bgpApplies, dnsApplies, infostealerApplies, mobileAppsApplies } from '$lib/types/target';
	import { ENRICHMENT_LABELS, type EnrichmentKind, type Target } from '$lib/types/target';
	import { DnsRecordType } from '$lib/types/dns';
	import { TaskStatus } from '$lib/types/task-status';
	import type { TargetDetailRead } from '$lib/types/target-detail';
	import type { TargetSummaryRead } from '$lib/types/target-summary';
	import type { InfostealerReport } from '$lib/types/infostealer';
	import type { MobileAppsReport } from '$lib/types/mobile-apps';
	import { MOBILE_APPS_LABEL, MOBILE_APPS_TAB } from '$lib/config/mobile-apps';
	import type { ScanRead, ScanStatus } from '$lib/types/scan';
	import type { HostingComposition } from '$lib/types/hosting';
	import type { InterestPage } from '$lib/types/interest';
	import type { SoftwareCoverage, SoftwareFacets } from '$lib/types/software';
	import type { DashboardCertBucket, DashboardExposure } from '$lib/types/dashboard';
	import type { AiSummary, Facet, HygieneSummary } from '$lib/utilities/scan-insights';
	import type { DomainPostureSummary } from '$lib/types/domain-posture';
	import type { IpFacetSet } from '$lib/utilities/ip-groups';
	import type { ScanExposure } from '$lib/utilities/services';
	import type { ScanVulnerabilities } from '$lib/utilities/vulns';
	import { Button } from '$lib/components/ui/button';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { ApiError } from '$lib/api/client';
	import BackLink from '$lib/components/back-link.svelte';
	import LoadNotice from '$lib/components/load-notice.svelte';
	import * as Tabs from '$lib/components/ui/tabs';
	import SectionTabs, { type SectionTab } from '$lib/components/section-tabs.svelte';
	import { Spinner } from '$lib/components/ui/spinner';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import TargetHeader from '$lib/components/targets/target-detail/target-header.svelte';
	import GenerateReportDialog from '$lib/components/reports/generate-dialog.svelte';
	import TargetHeaderSkeleton from '$lib/components/targets/target-detail/target-header-skeleton.svelte';
	import SurfaceStrip from '$lib/components/targets/target-detail/overview/surface-strip.svelte';
	import FindingsCell from '$lib/components/targets/target-detail/overview/findings-cell.svelte';
	import PostureCell from '$lib/components/targets/target-detail/overview/posture-cell.svelte';
	import HostingCell from '$lib/components/targets/target-detail/overview/hosting-cell.svelte';
	import IdentityCell from '$lib/components/targets/target-detail/overview/identity-cell.svelte';
	import ProgramsCell from '$lib/components/targets/target-detail/overview/programs-cell.svelte';
	import MonitoringCell from '$lib/components/targets/target-detail/overview/monitoring-cell.svelte';
	import SeedsCell from '$lib/components/targets/target-detail/overview/seeds-cell.svelte';
	import EstateTray from '$lib/components/targets/estate-tray.svelte';
	import LookalikeTray from '$lib/components/lookalikes/lookalike-tray.svelte';
	import LookalikeCell from '$lib/components/lookalikes/lookalike-cell.svelte';
	import { lookalikesApi } from '$lib/api/lookalikes';
	import CloudStorageTab from '$lib/components/cloud-storage/cloud-storage-tab.svelte';
	import { cloudStorageApi } from '$lib/api/cloud-storage';
	import {
		CLOUD_STORAGE_TAB,
		CLOUD_STORAGE_TAB_ICON,
		CLOUD_STORAGE_TAB_LABEL
	} from '$lib/config/cloud-storage';
	import type { CloudBucketSummary } from '$lib/types/cloud-storage';
	import type { LookalikeSummary } from '$lib/types/lookalike';
	import ActivityCell from '$lib/components/targets/target-detail/overview/activity-cell.svelte';
	import ReachabilityCell, {
		reachabilityStates
	} from '$lib/components/targets/target-detail/overview/reachability-cell.svelte';
	import TargetBriefing from '$lib/components/targets/target-detail/overview/target-briefing.svelte';
	import ServicesCell from '$lib/components/dashboard/services-cell.svelte';
	import TechCell from '$lib/components/dashboard/tech-cell.svelte';
	import HygieneCell from '$lib/components/dashboard/hygiene-cell.svelte';
	import AiCell from '$lib/components/dashboard/ai-cell.svelte';
	import DomainPostureCell from '$lib/components/dashboard/domain-posture-cell.svelte';
	import SoftwareCell from '$lib/components/dashboard/software-cell.svelte';
	import CertsCell from '$lib/components/dashboard/certs-cell.svelte';
	import ExposuresCell from '$lib/components/dashboard/exposures-cell.svelte';
	import {
		CERT_FILTER,
		EXPIRING_FILTER
	} from '$lib/components/scans/results/overview/posture-panel.svelte';
	import { buildTargetIntel } from '$lib/components/targets/target-detail/overview/derive';
	import TargetWebAssets from '$lib/components/targets/target-detail/target-web-assets.svelte';
	import DnsTab from '$lib/components/targets/target-detail/dns/dns-tab.svelte';
	import WhoisTab from '$lib/components/targets/target-detail/whois/whois-tab.svelte';
	import BgpTab from '$lib/components/targets/target-detail/bgp/bgp-tab.svelte';
	import InfostealerTab from '$lib/components/targets/target-detail/infostealer/infostealer-tab.svelte';
	import InfostealerCell from '$lib/components/targets/target-detail/overview/infostealer-cell.svelte';
	import MobileAppsTab from '$lib/components/targets/target-detail/mobile-apps/mobile-apps-tab.svelte';
	import MobileAppsCell from '$lib/components/targets/target-detail/overview/mobile-apps-cell.svelte';
	import Smartphone from '@lucide/svelte/icons/smartphone';
	import { ROUTES, routeLabels } from '$lib/config/routes';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import type { IconComponent } from '$lib/config/icons';
	import { NOW_TICK_MS } from '$lib/constants';
	import { isLiveStatus, CANCEL_SCAN_BODY } from '$lib/utilities/scan-status';
	import { downloadBlob } from '$lib/utilities/download';
	import { csvCell } from '$lib/utilities/csv';

	const TABS = [
		'overview',
		'web-assets',
		'dns',
		'whois',
		'bgp',
		'infostealer',
		MOBILE_APPS_TAB,
		CLOUD_STORAGE_TAB,
		'notes'
	] as const;
	type TabKey = (typeof TABS)[number];
	const TAB_DEFS: Record<TabKey, { label: string; icon: IconComponent }> = {
		overview: { label: 'Overview', icon: LayoutDashboard },
		'web-assets': {
			label: SURFACE[SurfaceDimension.WEB_ASSETS].label,
			icon: SURFACE[SurfaceDimension.WEB_ASSETS].icon
		},
		dns: { label: 'DNS', icon: Network },
		whois: { label: 'WHOIS', icon: FileText },
		bgp: { label: 'BGP', icon: Router },
		infostealer: { label: 'Infostealers', icon: KeyRound },
		[MOBILE_APPS_TAB]: { label: MOBILE_APPS_LABEL, icon: Smartphone },
		[CLOUD_STORAGE_TAB]: { label: CLOUD_STORAGE_TAB_LABEL, icon: CLOUD_STORAGE_TAB_ICON },
		notes: { label: 'Notes', icon: StickyNote }
	};
	const ENRICHMENT_POLL_MS = 2500;
	const MAX_ENRICHMENT_POLLS = 30;
	const HISTORY_SIZE = 12;
	const EXPOSURE_ROWS = 6;
	const panel = 'mr-0 mb-0 overflow-hidden rounded-xl border shadow-sm';
	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];

	const targetId = $derived(page.params.id ?? '');

	let target = $state<Target | null>(null);
	let isLoading = $state(true);
	let error = $state<string | null>(null);
	let missing = $state(false);
	let showDeleteDialog = $state(false);
	let reportOpen = $state(false);
	let isDeleting = $state(false);
	let showLaunchModal = $state(false);
	let cancelOpen = $state(false);
	let cancelling = $state(false);

	let detail = $state<TargetDetailRead | null>(null);
	let detailLoading = $state(true);
	let detailError = $state<string | null>(null);
	let summary = $state<TargetSummaryRead | null>(null);
	let summaryLoading = $state(true);
	let summaryError = $state<string | null>(null);
	let history = $state<ScanRead[]>([]);
	let historyLoaded = $state(false);
	let historyTotal = $state<number | null>(null);
	let programs = $state<ProgramMatch[]>([]);
	let estate = $state<TargetEstate | null>(null);
	let lookalikes = $state<LookalikeSummary | null>(null);
	let cloud = $state<CloudBucketSummary | null>(null);
	let cloudSettled = $state(false);
	let programsLoaded = false;
	let ipFacets = $state<IpFacetSet | null>(null);
	let hosting = $state<HostingComposition | null>(null);
	let tech = $state<Facet[] | null>(null);
	let hygiene = $state<HygieneSummary | null>(null);
	let ai = $state<AiSummary | null>(null);
	let posture = $state<DomainPostureSummary | null>(null);
	let postureHosts = $state<HygieneSummary | null>(null);
	let certBuckets = $state<DashboardCertBucket[] | null>(null);
	let reach = $state<Record<string, number> | null>(null);
	let reachCapped = $state<Record<string, boolean>>({});
	let exposures = $state<InterestPage | null>(null);
	let exposure = $state<ScanExposure | null>(null);
	let vulns = $state<ScanVulnerabilities | null>(null);
	let software = $state<{ facets: SoftwareFacets; coverage: SoftwareCoverage } | null>(null);
	let stealer = $state<InfostealerReport | null>(null);
	let stealerLoading = $state(false);
	let apps = $state.raw<MobileAppsReport | null>(null);
	let appsLoading = $state(false);
	let extrasLoading = $state(false);
	const notLoaded = new SvelteSet<string>();

	function loaded(section: string) {
		notLoaded.delete(section);
	}
	function notLoadedNow(section: string) {
		notLoaded.add(section);
	}
	let creator = $state<string | null>(null);
	let refreshing = $state<Record<string, boolean>>({});
	let pollTimer: ReturnType<typeof setInterval> | null = null;
	let tabsHeight = $state(0);
	let tabsEl = $state<HTMLElement | null>(null);
	let headerEl = $state<HTMLElement | null>(null);
	let condensed = $state(false);
	let now = $state(Date.now());

	let showDns = $derived(!!target && dnsApplies(target.target_type));
	let showBgp = $derived(!!target && bgpApplies(target.target_type));
	let showStealer = $derived(!!target && infostealerApplies(target.target_type));
	let showApps = $derived(!!target && mobileAppsApplies(target.target_type));
	let detailFailed = $derived(!detail && !!detailError && !detailLoading);
	let summaryFailed = $derived(!summary && !!summaryError && !summaryLoading);
	let whoisStatus = $derived(detail?.whois_status ?? target?.whois_status ?? TaskStatus.PENDING);
	let dnsStatus = $derived(detail?.dns_status ?? target?.dns_status ?? TaskStatus.PENDING);
	let bgpStatus = $derived(detail?.bgp_status ?? target?.bgp_status ?? TaskStatus.PENDING);
	let stealerStatus = $derived(
		detail?.infostealer_status ?? target?.infostealer_status ?? TaskStatus.SKIPPED
	);
	let stealerTotal = $derived(detail?.infostealer?.total ?? 0);
	let appsStatus = $derived(
		detail?.mobile_apps_status ?? target?.mobile_apps_status ?? TaskStatus.SKIPPED
	);
	let appsTotal = $derived(detail?.mobile_apps?.total ?? 0);
	let intel = $derived(target ? buildTargetIntel(target, detail) : { rail: [], checks: [] });
	let latest = $derived(summary?.latest_scan ?? null);
	let live = $derived(!!latest && isLiveStatus(latest.status as ScanStatus));
	let run = $derived(live && latest ? liveScans.runFor(latest.id) : undefined);
	let dnsRecords = $derived(
		(detail?.dns?.records ?? []).filter((r) => r.record_type !== DnsRecordType.CDN).length
	);
	const scanFor = (key: SurfaceDimension) =>
		summary?.surface.find((m) => m.key === key && m.covered)?.scan_id ?? null;
	let webScanId = $derived(scanFor(SurfaceDimension.WEB_ASSETS));
	let ipsScanId = $derived(scanFor(SurfaceDimension.IPS));
	let servicesScanId = $derived(scanFor(SurfaceDimension.SERVICES));
	let vulnScanId = $derived(summary?.risk.scan_id ?? null);
	let softwareScanId = $derived(scanFor(SurfaceDimension.SOFTWARE));
	let notesTotal = $state<number | null>(null);
	let tabCounts = $derived<Partial<Record<TabKey, number>>>({
		'web-assets': summary?.inventory_total,
		dns: detail?.dns ? dnsRecords : undefined,
		bgp: detail?.bgp?.announced_prefixes.length || undefined,
		infostealer: stealerTotal ? detail?.infostealer?.host_count : undefined,
		[MOBILE_APPS_TAB]: appsTotal || undefined,
		[CLOUD_STORAGE_TAB]: cloud?.total || undefined,
		notes: notesTotal ?? undefined
	});
	let bgpHasData = $derived(
		!!detail?.bgp &&
			(!!detail.bgp.as_overview ||
				detail.bgp.announced_prefixes.length > 0 ||
				detail.bgp.network_info.length > 0 ||
				detail.bgp.prefix_overview.length > 0)
	);
	const inFlight = (s: TaskStatus) => s === TaskStatus.PENDING || s === TaskStatus.QUERYING;
	let tabs = $derived(
		TABS.filter((t) => {
			switch (t) {
				case 'web-assets':
					return summaryLoading || summaryFailed || live || (summary?.inventory_total ?? 0) > 0;
				case 'dns':
					return (
						showDns && (detailLoading || detailFailed || dnsRecords > 0 || inFlight(dnsStatus))
					);
				case 'whois':
					return detailLoading || detailFailed || !!detail?.whois || inFlight(whoisStatus);
				case 'bgp':
					return showBgp && (detailLoading || detailFailed || bgpHasData || inFlight(bgpStatus));
				case 'infostealer':
					return (
						showStealer &&
						(detailLoading || detailFailed || stealerTotal > 0 || inFlight(stealerStatus))
					);
				case MOBILE_APPS_TAB:
					return showApps && (detailFailed || appsTotal > 0 || inFlight(appsStatus));
				case CLOUD_STORAGE_TAB:
					return (
						(cloud?.total ?? 0) > 0 || (showDns && !cloudSettled && activeTab === CLOUD_STORAGE_TAB)
					);
				default:
					return true;
			}
		})
	);
	let sectionTabs = $derived<SectionTab[]>(
		tabs.map((key) => ({ value: key, ...TAB_DEFS[key], count: tabCounts[key] }))
	);
	let enrichedAt = $derived.by(() => {
		if (!target) return null;
		const times = [
			target.dns_status === TaskStatus.SUCCESS ? target.dns?.queried_at : null,
			target.whois_status === TaskStatus.SUCCESS ? target.whois?.queried_at : null,
			target.bgp_status === TaskStatus.SUCCESS ? target.bgp?.queried_at : null,
			stealerStatus === TaskStatus.SUCCESS ? detail?.infostealer?.checked_at : null,
			appsStatus === TaskStatus.SUCCESS ? detail?.mobile_apps?.checked_at : null
		]
			.filter((x): x is string => !!x)
			.map((x) => new Date(x).getTime());
		return times.length ? new Date(Math.max(...times)).toISOString() : null;
	});

	// cell visibility
	let showReach = $derived(!!reach && !!webScanId);
	let webObservedAt = $derived(
		summary?.surface.find((m) => m.key === SurfaceDimension.WEB_ASSETS)?.observed_at ?? null
	);
	let webRows = $derived(
		summary?.surface.find((m) => m.key === SurfaceDimension.WEB_ASSETS)?.value ?? null
	);

	let showFindings = $derived(!!vulnScanId && !!summary);
	let showPosture = $derived(
		detailLoading || intel.checks.length > 0 || (summary?.sensitive_services ?? 0) > 0
	);
	let showHosting = $derived(!!hosting && hosting.resolving > 0 && !!webScanId);
	let showServices = $derived(!!exposure && exposure.services > 0 && !!servicesScanId);
	let showTech = $derived((tech?.length ?? 0) > 0);
	let showHygiene = $derived((hygiene?.evaluated ?? 0) > 0);
	let showAi = $derived((ai?.found ?? 0) > 0 && !!servicesScanId);
	let showPostureZones = $derived((posture?.evaluated ?? 0) > 0);
	let showSoftware = $derived((software?.facets.product.length ?? 0) > 0);
	let showCerts = $derived(!!certBuckets && certBuckets.some((b) => b.count > 0));
	let showExposures = $derived((exposures?.summary.total ?? 0) > 0);
	let showLookalikes = $derived((lookalikes?.registered ?? 0) > 0);
	let compositionKeys = $derived(
		[
			showHosting && 'hosting',
			showServices && 'services',
			showTech && 'tech',
			showAi && 'ai',
			showHygiene && 'hygiene',
			showPostureZones && 'domain-posture',
			showLookalikes && 'lookalikes',
			showStealer && (stealer?.total ?? 0) > 0 && 'infostealer',
			showApps && (apps?.total ?? 0) > 0 && 'mobile-apps',
			showSoftware && 'software',
			showCerts && 'certs',
			showExposures && 'exposures'
		].filter((k): k is string => !!k)
	);
	let compositionSpans = $derived(packedSpans(compositionKeys.length));
	let identityKeys = $derived(
		[
			...intel.rail.map((g) => g.key),
			programs.length ? 'programs' : null,
			summary ? 'monitoring' : null,
			'seeds'
		].filter((k): k is string => !!k)
	);
	let identitySpans = $derived(packedSpans(identityKeys.length));
	let servicesExposure = $derived.by<DashboardExposure | null>(() => {
		const e = exposure;
		if (!e) return null;
		return {
			services: e.services,
			addresses: e.addresses,
			targets: 1,
			sensitive: e.sensitive,
			sensitive_targets: e.sensitive ? 1 : 0,
			bands: e.bands.map((b) => ({
				key: b.key,
				label: b.label,
				count: b.count,
				targets: 1,
				query: b.query
			})),
			top: []
		};
	});

	function resolveTab(raw: string | null): TabKey {
		if (!raw) return 'overview';
		const key = raw as TabKey;
		return (TABS as readonly string[]).includes(key) ? key : 'overview';
	}
	let activeTab = $state<TabKey>(resolveTab(page.url.searchParams.get('tab')));
	let webSeen = $state(false);
	let appsSeen = $state(false);

	$effect(() => {
		const fromUrl = resolveTab(page.url.searchParams.get('tab'));
		untrack(() => activateTab(fromUrl));
	});

	$effect(() => {
		if (activeTab === 'web-assets') webSeen = true;
		if (activeTab === MOBILE_APPS_TAB) appsSeen = true;
	});

	$effect(() => {
		if (shownId === targetId && target && detail && summary && !tabs.includes(activeTab))
			setTab('overview');
	});

	function activateTab(tab: TabKey) {
		if (tab === activeTab) return;
		// The sticky tabs share a scroll container. Start the next panel below the tab bar.
		if (condensed) tabsEl?.scrollIntoView({ block: 'start' });
		activeTab = tab;
	}

	function setTab(value: string) {
		if (!value) return;
		activateTab(value as TabKey);
		if (!browser) return;
		const params = new SvelteURLSearchParams(untrack(() => page.url.searchParams));
		if (value === 'overview') params.delete('tab');
		else params.set('tab', value);
		const query = params.toString();
		try {
			replaceState(query ? `?${query}` : location.pathname, {});
		} catch {
			// history is unavailable during hydration
		}
	}

	function onKeydown(e: KeyboardEvent) {
		if (e.metaKey || e.ctrlKey || e.altKey) return;
		const t = e.target as HTMLElement | null;
		if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
		if (document.querySelector('[role=dialog],[role=alertdialog],[role=menu]')) return;
		const n = Number(e.key);
		if (n >= 1 && n <= tabs.length) setTab(tabs[n - 1]);
	}

	let adoptedFor: string | null = null;

	function adoptProject(id: string, projectId: string) {
		adoptedFor = id;
		if (projectsStore.activeProject?.id === projectId) return;
		const owner = projectsStore.projects.find((p) => p.id === projectId);
		if (!owner) return;
		programsLoaded = false;
		projectsStore.setActiveProject(owner);
	}

	async function fetchTarget() {
		const id = targetId;
		isLoading = true;
		error = null;
		missing = false;
		try {
			const fresh = await targetsApi.get(id);
			if (id !== targetId) return;
			target = fresh;
			breadcrumbStore.set(id, fresh.target_value);
			if (auth.user)
				recent.record(auth.user.id, fresh.project_id, {
					kind: 'target',
					id,
					label: fresh.target_value
				});
		} catch (e) {
			if (id === targetId && !target) {
				if (e instanceof ApiError && e.status === 404) missing = true;
				else error = e instanceof Error ? e.message : 'Target not loaded';
				breadcrumbStore.set(id, id.slice(0, 8));
			}
		} finally {
			if (id === targetId) isLoading = false;
		}
	}

	async function fetchDetail(silent = false) {
		const id = targetId;
		if (!silent) detailLoading = true;
		try {
			const fresh = await targetsApi.getDetail(id);
			if (id !== targetId) return;
			detail = fresh;
			detailError = null;
		} catch (e) {
			if (id === targetId) detailError = e instanceof Error ? e.message : 'Enrichment not loaded';
		} finally {
			if (!silent && id === targetId) detailLoading = false;
		}
	}

	async function fetchSummary(silent = false) {
		const project = projectsStore.activeProject;
		if (!project) return;
		const id = targetId;
		if (!silent) summaryLoading = true;
		try {
			const fresh = await targetsApi.getSummary(id, project.id);
			if (id !== targetId) return;
			summary = fresh;
			summaryError = null;
			loaded('Surface');
		} catch (e) {
			if (id !== targetId) return;
			summaryError = e instanceof Error ? e.message : 'Summary not loaded';
			notLoadedNow('Surface');
		} finally {
			if (!silent && id === targetId) summaryLoading = false;
		}
	}

	function historyPage(projectId: string, id: string, page: number) {
		return scansApi.list(projectId, {
			target_id: id,
			page,
			size: HISTORY_SIZE,
			sort_by: 'started',
			sort_dir: 'desc',
			include_focused: true
		});
	}

	async function fetchHistory() {
		const project = projectsStore.activeProject;
		if (!project) return;
		const id = targetId;
		try {
			const res = await historyPage(project.id, id, 1);
			if (id !== targetId) return;
			history = res.items;
			historyTotal = res.total;
			loaded('Runs');
		} catch {
			if (id === targetId) notLoadedNow('Runs');
		} finally {
			if (id === targetId) historyLoaded = true;
		}
	}

	async function fetchPrograms() {
		const project = projectsStore.activeProject;
		if (!project || !capabilitiesStore.has(Capability.BOUNTY_PROGRAMS) || !may(Feature.BOUNTY_HUB))
			return;
		const id = targetId;
		try {
			const items = (await targetsApi.getPrograms(id, project.id)).items;
			if (id !== targetId) return;
			programs = items;
			loaded('Programs');
		} catch {
			if (id === targetId) notLoadedNow('Programs');
		}
	}

	const queued = requestPool();

	async function settle<T>(section: string, work: Promise<T>, apply: (value: T) => void) {
		const id = targetId;
		try {
			const value = await work;
			if (id !== targetId) return;
			apply(value);
			loaded(section);
		} catch {
			if (id === targetId) notLoadedNow(section);
		}
	}

	function certBucketsOf(buckets: { key: string; label: string; count: number }[]) {
		return buckets.map((b) => ({
			key: b.key,
			label: b.label,
			count: b.count,
			query: CERT_FILTER[b.key] ?? EXPIRING_FILTER
		}));
	}

	let estateFor: string | null = null;
	async function fetchEstate(scanId: string | null) {
		const project = projectsStore.activeProject;
		const key = scanId ?? 'none';
		if (!project || estateFor === key) return;
		estateFor = key;
		await Promise.all([
			settle(
				'Estate',
				queued(() => targetsApi.getEstate(targetId, project.id, scanId)),
				(e) => {
					estate = e;
				}
			),
			fetchLookalikes(),
			fetchCloud()
		]);
	}

	async function fetchLookalikes() {
		const project = projectsStore.activeProject;
		if (!project || !showDns) return;
		await settle(
			'Lookalike domains',
			queued(() => lookalikesApi.target(project.id, targetId)),
			(l) => {
				lookalikes = l;
			}
		);
	}

	async function fetchCloud() {
		const project = projectsStore.activeProject;
		const id = targetId;
		if (project && showDns) {
			await settle(
				'Cloud storage',
				queued(() => cloudStorageApi.target(project.id, targetId)),
				(c) => {
					cloud = c;
				}
			);
		}
		if (id === targetId) cloudSettled = true;
	}

	let webFor: string | null = null;
	async function fetchWebExtras(scanId: string) {
		const project = projectsStore.activeProject;
		if (!project || webFor === scanId) return;
		webFor = scanId;
		certBuckets = null;
		extrasLoading = true;
		const reachQueries = reachabilityStates(showDns).map((s) => s.query);
		await Promise.all([
			settle(
				'Hosting',
				queued(() => subdomainsApi.hosting(project.id, scanId)),
				(h) => (hosting = h)
			),
			settle(
				'Technology',
				queued(() => subdomainsApi.facets(project.id, scanId)).then((f) => f.tech),
				(t) => (tech = t)
			),
			settle(
				'Web hygiene',
				queued(() => subdomainsApi.hygiene(project.id, scanId)),
				(h) => (hygiene = h)
			),
			settle(
				'Domain posture',
				queued(() => domainPostureApi.target(project.id, targetId)),
				(p) => (posture = p)
			),
			settle(
				'Domain posture',
				queued(() => subdomainsApi.posture(project.id, scanId)),
				(p) => (postureHosts = p)
			),
			settle(
				'Certificates',
				queued(() => subdomainsApi.insights(project.id, scanId)).then((i) =>
					certBucketsOf(i.cert_buckets)
				),
				(b) => {
					if (webFor === scanId) certBuckets = b;
				}
			),
			settle(
				'Reachability',
				queued(() => subdomainsApi.counts(project.id, scanId, reachQueries)),
				(r) => {
					reach = r.counts;
					reachCapped = r.capped;
				}
			),
			settle(
				'Exposures',
				queued(() => interestApi.scan(scanId, { limit: EXPOSURE_ROWS })),
				(p) => (exposures = p)
			)
		]);
		if (webFor === scanId) extrasLoading = false;
	}

	let geoFor: string | null = null;
	async function fetchGeography(scanId: string) {
		const project = projectsStore.activeProject;
		if (!project || geoFor === scanId) return;
		geoFor = scanId;
		ipFacets = null;
		await settle(
			'Geography',
			queued(() => ipsApi.facets(project.id, scanId)),
			(f) => {
				if (geoFor === scanId) ipFacets = f;
			}
		);
	}

	let servicesFor: string | null = null;
	async function fetchServices(scanId: string) {
		const project = projectsStore.activeProject;
		if (!project || servicesFor === scanId) return;
		servicesFor = scanId;
		await Promise.all([
			settle(
				'Services',
				queued(() => servicesApi.exposure(project.id, scanId)),
				(e) => (exposure = e)
			),
			settle(
				'AI services',
				queued(() => servicesApi.ai(project.id, scanId)),
				(a) => (ai = a)
			)
		]);
	}

	let vulnsFor: string | null = null;
	async function fetchVulns(scanId: string) {
		const project = projectsStore.activeProject;
		if (!project || vulnsFor === scanId) return;
		vulnsFor = scanId;
		vulns = null;
		await settle(
			'Findings',
			queued(() => vulnerabilitiesApi.overview(project.id, scanId)),
			(v) => {
				if (vulnsFor === scanId) vulns = v;
			}
		);
	}

	let softwareFor: string | null = null;
	async function fetchSoftware(scanId: string) {
		const project = projectsStore.activeProject;
		if (!project || softwareFor === scanId) return;
		softwareFor = scanId;
		await settle(
			'Software CVEs',
			Promise.all([
				queued(() => softwareApi.facets(project.id, scanId)),
				queued(() => softwareApi.coverage(project.id, scanId))
			]).then(([facets, coverage]) => ({ facets, coverage })),
			(s) => (software = s)
		);
	}

	let stealerFor: string | null = null;
	async function fetchStealer() {
		if (!stealerTotal) {
			stealer = null;
			stealerFor = null;
			return;
		}
		const key = `${detail?.infostealer?.checked_at}|${webScanId ?? ''}`;
		if (stealerFor === key) return;
		stealerFor = key;
		stealerLoading = true;
		await settle(
			'Infostealer infections',
			queued(() => targetsApi.getInfostealer(targetId, webScanId)),
			(r) => (stealer = r)
		);
		if (stealerFor === key) stealerLoading = false;
	}

	let appsFor: string | null = null;
	async function fetchApps() {
		if (!appsTotal) {
			appsLoading = false;
			loaded(MOBILE_APPS_LABEL);
			apps = null;
			appsFor = null;
			return;
		}
		const key = `${detail?.mobile_apps?.checked_at}`;
		if (appsFor === key) return;
		const id = targetId;
		appsFor = key;
		apps = null;
		appsLoading = true;
		await settle(
			MOBILE_APPS_LABEL,
			queued(() => targetsApi.getMobileApps(id)),
			(r) => {
				if (appsFor === key) apps = r;
			}
		);
		if (targetId === id && appsFor === key) appsLoading = false;
	}

	function pickHosting(query: string) {
		if (!webScanId) return;
		goto(ROUTES.scanTab(webScanId, WEB.tab, { [WEB.queryParam]: query }));
	}

	function hasPendingEnrichment(): boolean {
		if (inFlight(whoisStatus)) return true;
		if (showDns && inFlight(dnsStatus)) return true;
		if (showBgp && inFlight(bgpStatus)) return true;
		if (showStealer && inFlight(stealerStatus)) return true;
		if (showApps && inFlight(appsStatus)) return true;
		return false;
	}

	function stopPolling() {
		if (pollTimer) {
			clearInterval(pollTimer);
			pollTimer = null;
		}
	}

	function startPolling() {
		stopPolling();
		let attempts = 0;
		pollTimer = setInterval(async () => {
			attempts += 1;
			await Promise.all([fetchDetail(true), fetchTarget()]);
			if (!hasPendingEnrichment() || attempts >= MAX_ENRICHMENT_POLLS) {
				stopPolling();
				estateFor = null;
				fetchEstate(webScanId);
			}
		}, ENRICHMENT_POLL_MS);
	}

	function refreshAll(silent = true) {
		fetchSummary(silent);
		fetchHistory();
		if (!programsLoaded) {
			programsLoaded = true;
			fetchPrograms();
		}
	}

	let shownId = $state<string | null>(null);
	function resetTarget(id: string) {
		if (shownId && shownId !== id) breadcrumbStore.remove(shownId);
		shownId = id;
		stopPolling();
		target = null;
		error = detailError = summaryError = null;
		programs = [];
		programsLoaded = false;
		estate = lookalikes = cloud = ipFacets = hosting = tech = hygiene = ai = null;
		cloudSettled = false;
		posture = postureHosts = certBuckets = reach = exposures = exposure = null;
		vulns = software = summary = detail = stealer = null;
		stealerFor = null;
		stealerLoading = false;
		apps = null;
		appsFor = null;
		appsLoading = false;
		appsSeen = activeTab === MOBILE_APPS_TAB;
		history = [];
		historyLoaded = false;
		historyTotal = null;
		notesTotal = null;
		notLoaded.clear();
		webFor = geoFor = servicesFor = vulnsFor = softwareFor = estateFor = null;
		summaryLoading = detailLoading = true;
	}

	$effect(() => {
		const id = targetId;
		untrack(() => resetTarget(id));
	});

	$effect(() => {
		const id = targetId;
		if (id) {
			untrack(() => {
				fetchTarget();
				fetchDetail();
			});
		}
	});

	$effect(() => {
		if (target && untrack(hasPendingEnrichment) && !pollTimer) untrack(startPolling);
	});

	$effect(() => {
		const owner = target?.project_id;
		const id = targetId;
		if (!owner || !projectsStore.projects.length || adoptedFor === id) return;
		untrack(() => adoptProject(id, owner));
	});

	$effect(() => {
		const project = projectsStore.activeProject;
		const id = targetId;
		if (project && id) untrack(() => refreshAll(false));
	});

	$effect(() => {
		if (liveScans.completedTick > 0) untrack(() => refreshAll());
	});

	$effect(() => {
		if (!live) return;
		const tick = setInterval(() => (now = Date.now()), NOW_TICK_MS);
		const poll = setInterval(() => refreshAll(), 15_000);
		return () => {
			clearInterval(tick);
			clearInterval(poll);
		};
	});

	let loadIssues = $derived([...(detailError ? ['Enrichment'] : []), ...notLoaded]);

	function retryLoads() {
		if (detailError) void fetchDetail();
		refreshSections();
	}

	function refreshSections() {
		webFor =
			geoFor =
			servicesFor =
			vulnsFor =
			softwareFor =
			estateFor =
			stealerFor =
			appsFor =
				null;
		void fetchApps();
		void fetchStealer();
		void fetchSummary();
		void fetchHistory();
		void fetchPrograms();
		void fetchEstate(webScanId);
		if (webScanId) void fetchWebExtras(webScanId);
		if (ipsScanId) void fetchGeography(ipsScanId);
		if (servicesScanId) void fetchServices(servicesScanId);
		if (vulnScanId) void fetchVulns(vulnScanId);
		if (softwareScanId) void fetchSoftware(softwareScanId);
	}

	$effect(() => {
		const scanId = webScanId;
		if (scanId) untrack(() => fetchWebExtras(scanId));
		else {
			webFor = null;
			certBuckets = null;
		}
	});
	$effect(() => {
		const scanId = webScanId;
		if (!summaryLoading && target) untrack(() => fetchEstate(scanId));
	});
	$effect(() => {
		void [webScanId, detail?.infostealer?.checked_at, stealerTotal];
		if (!summaryLoading && !detailLoading) untrack(fetchStealer);
	});
	$effect(() => {
		void [detail?.mobile_apps?.checked_at, appsTotal];
		if (!detailLoading) untrack(fetchApps);
	});
	$effect(() => {
		const scanId = ipsScanId;
		if (scanId) untrack(() => fetchGeography(scanId));
		else {
			geoFor = null;
			ipFacets = null;
		}
	});
	$effect(() => {
		const scanId = servicesScanId;
		if (scanId) untrack(() => fetchServices(scanId));
	});
	$effect(() => {
		const scanId = vulnScanId;
		if (scanId) untrack(() => fetchVulns(scanId));
		else {
			vulnsFor = null;
			vulns = null;
		}
	});
	$effect(() => {
		const scanId = softwareScanId;
		if (scanId) untrack(() => fetchSoftware(scanId));
	});

	$effect(() => {
		const id = target?.created_by;
		creator = null;
		if (!id) return;
		usersApi
			.getSummary(id)
			.then((u) => {
				if (target?.created_by === id) creator = u.username;
			})
			.catch(() => {});
	});

	$effect(() => {
		const el = headerEl;
		if (!el) return;
		const io = new IntersectionObserver(([entry]) => (condensed = !entry.isIntersecting), {
			threshold: 0
		});
		io.observe(el);
		return () => io.disconnect();
	});

	onDestroy(() => {
		stopPolling();
		if (targetId) breadcrumbStore.remove(targetId);
	});

	function handleScan() {
		if (!target) return;
		showLaunchModal = true;
	}

	async function confirmCancel() {
		if (!latest) return;
		cancelling = true;
		const ok = await liveScans.cancel(latest);
		cancelling = false;
		if (ok) {
			cancelOpen = false;
			toast.success('Scan cancelled');
			refreshAll();
		} else toast.error('Scan not cancelled');
	}

	async function setSeedScans(on: boolean) {
		if (!target) return;
		const before = target.seed_scans;
		target = { ...target, seed_scans: on };
		try {
			await targetsApi.update(targetId, { seed_scans: on });
		} catch {
			target = target ? { ...target, seed_scans: before } : target;
			toast.error('Setting not saved');
		}
	}

	async function setNewChecks(on: boolean) {
		if (!target) return;
		const before = target.new_checks;
		target = { ...target, new_checks: on };
		try {
			await targetsApi.update(targetId, { new_checks: on });
			void fetchSummary(true);
		} catch {
			target = target ? { ...target, new_checks: before } : target;
			toast.error('Setting not saved');
		}
	}

	async function handleRefreshEnrichment() {
		if (!target) return;
		const requests: Promise<unknown>[] = [targetsApi.refreshWhois(target.id)];
		if (showDns) requests.push(targetsApi.refreshDns(target.id));
		if (showBgp) requests.push(targetsApi.refreshBgp(target.id));
		if (showStealer) requests.push(targetsApi.refreshInfostealer(target.id));
		if (showApps) requests.push(targetsApi.refreshMobileApps(target.id));
		const results = await Promise.allSettled(requests);
		const failed = results.filter((r) => r.status === 'rejected').length;
		if (failed === results.length) toast.error('Enrichment refresh not started');
		else if (failed > 0) toast.error(`${failed} of ${results.length} lookups not started`);
		else toast.success('Enrichment refresh started');
		await fetchTarget();
		startPolling();
	}

	async function refreshOne(kind: EnrichmentKind) {
		if (!target) return;
		const call = {
			dns: targetsApi.refreshDns,
			whois: targetsApi.refreshWhois,
			bgp: targetsApi.refreshBgp,
			infostealer: targetsApi.refreshInfostealer,
			mobile_apps: targetsApi.refreshMobileApps
		}[kind];
		const label = ENRICHMENT_LABELS[kind];
		refreshing = { ...refreshing, [kind]: true };
		try {
			await call(target.id);
			toast.success(`${label} refresh started`);
			await fetchTarget();
			startPolling();
		} catch {
			toast.error(`${label} refresh not started`);
		} finally {
			refreshing = { ...refreshing, [kind]: false };
		}
	}

	function patchTarget(patch: Partial<Target>) {
		if (target) target = { ...target, ...patch };
	}

	const fileName = (ext: string) =>
		`${(target?.target_value ?? 'target').replace(/[^a-z0-9.-]+/gi, '_')}.${ext}`;

	function handleExportJson() {
		if (!target) return;
		downloadBlob(
			fileName('json'),
			JSON.stringify({ target, detail, summary, scans: history, estate }, null, 2),
			'application/json'
		);
		toast.success('Target exported as JSON');
	}

	function handleExportCsv() {
		if (!target) return;
		const rows: [string, string][] = [
			['target_value', target.target_value],
			['target_type', target.target_type],
			['display_name', target.display_name ?? ''],
			['whois_status', target.whois_status],
			['dns_status', target.dns_status],
			['bgp_status', target.bgp_status],
			['infostealer_status', target.infostealer_status],
			['mobile_apps_status', target.mobile_apps_status],
			['organizations', target.organizations.map((o) => o.name).join('; ')],
			['tags', target.tags.map((t) => t.name).join('; ')],
			['scans', String(summary?.scans_total ?? 0)],
			...(summary?.surface ?? []).map(
				(m) =>
					[m.label.toLowerCase().replace(/\s+/g, '_'), String(m.value ?? '')] as [string, string]
			),
			...intel.rail.flatMap((g) =>
				g.rows.map(
					(r) =>
						[`${g.key}_${r.label.toLowerCase().replace(/\s+/g, '_')}`, r.value] as [string, string]
				)
			),
			['created_at', target.created_at],
			['updated_at', target.updated_at]
		];
		const csv = ['field,value', ...rows.map(([k, v]) => `${csvCell(k)},${csvCell(v)}`)].join('\n');
		downloadBlob(fileName('csv'), csv, 'text/csv');
		toast.success('Target exported as CSV');
	}

	async function confirmDelete() {
		if (!target) return;
		const value = target.target_value;
		isDeleting = true;
		const ok = await targetsStore.deleteTarget(target.id);
		isDeleting = false;
		if (!ok) {
			toast.error('Target not deleted');
			return;
		}
		toast.success(`Target ${value} deleted`);
		showDeleteDialog = false;
		goto(ROUTES.targets);
	}
</script>

<svelte:head><title>{pageTitle(target?.target_value ?? routeLabels.targets)}</title></svelte:head>

<svelte:window onkeydown={onKeydown} />

<div class="flex w-full flex-col gap-6">
	<BackLink href={ROUTES.targets} label="Targets" />

	{#if isLoading && !target}
		<TargetHeaderSkeleton tab={activeTab} />
	{:else if error}
		<EmptyState icon={TriangleAlert} title="Target not loaded" description={error}>
			<Button size="sm" variant="outline" onclick={() => fetchTarget()}>Retry</Button>
		</EmptyState>
	{:else if missing}
		<EmptyState icon={SearchX} title="Target not found">
			<Button size="sm" variant="outline" href={ROUTES.targets}>
				<ArrowLeft class="size-3.5" />
				{routeLabels.targets}
			</Button>
		</EmptyState>
	{:else if target}
		<div bind:this={headerEl}>
			<TargetHeader
				{target}
				{creator}
				{live}
				onScan={handleScan}
				onCancel={() => (cancelOpen = true)}
				onRefreshEnrichment={handleRefreshEnrichment}
				onExportJson={handleExportJson}
				onExportCsv={handleExportCsv}
				onDelete={() => (showDeleteDialog = true)}
				onReport={() => (reportOpen = true)}
				onChange={patchTarget}
			/>
		</div>

		{#if loadIssues.length && !detailLoading}
			<LoadNotice sections={loadIssues} busy={summaryLoading} onRetry={retryLoads} />
		{/if}

		<Tabs.Root
			bind:ref={tabsEl}
			value={activeTab}
			onValueChange={setTab}
			style="--target-tabs-h: {tabsHeight}px"
		>
			<div
				bind:clientHeight={tabsHeight}
				class="sticky top-0 z-30 -mx-6 border-b border-border bg-background/95 px-6 backdrop-blur supports-[backdrop-filter]:bg-background/80"
			>
				<div class="flex items-center gap-4">
					{#if condensed}
						<div
							class="hidden shrink-0 items-center gap-2 border-r border-border py-2 pr-4 sm:flex"
						>
							<span class="font-mono text-sm">{target.target_value}</span>
							{#if live}
								<Spinner class="size-3.5 text-info" />
							{/if}
						</div>
					{/if}
					<SectionTabs fill shortcuts tabs={sectionTabs} />
				</div>
			</div>

			<Tabs.Content value="overview" class="mt-4">
				{@const currentTarget = target}
				<div data-target-overview class="flex min-w-0 flex-col gap-4">
					{#snippet scanHistory()}
						<ActivityCell
							target={currentTarget}
							{creator}
							{summary}
							{history}
							total={historyTotal}
							loaded={historyLoaded}
							loadPage={(page) => historyPage(currentTarget.project_id, currentTarget.id, page)}
							{vulns}
							{run}
							{now}
						/>
					{/snippet}
					{#if summary}
						{#key target.id}
							<TargetBriefing
								{summary}
								{detail}
								{vulns}
								{cloud}
								certs={certBuckets}
								countries={ipFacets?.country ?? []}
								{ipsScanId}
								{history}
								{scanHistory}
							/>
						{/key}
					{:else if summaryFailed}
						<div class="rounded-xl border bg-card px-5 py-2">{@render scanHistory()}</div>
					{/if}
					<SurfaceStrip
						active={activeTab === 'overview'}
						targetId={target.id}
						{summary}
						loading={summaryLoading}
						failed={summaryFailed}
						{history}
						{run}
					/>

					{#if estate && estate.counts.untracked > 0}
						<EstateTray
							count={estate.counts.untracked}
							subject={target.target_value}
							domains={estate.domains}
							providers={estate.providers}
							neighbours={estate.neighbours}
						/>
					{/if}

					{#if lookalikes && lookalikes.registered > 0 && projectsStore.activeProject}
						<LookalikeTray
							summary={lookalikes}
							projectId={projectsStore.activeProject.id}
							onChanged={fetchLookalikes}
						/>
					{/if}

					{#if showReach || showFindings || showPosture}
						<h2 class="mt-2 text-base font-semibold tracking-tight">Risk and reachability</h2>
					{/if}
					{#if showReach && reach && webScanId}
						<div class="grid grid-cols-12 gap-4">
							<ReachabilityCell
								counts={reach}
								capped={reachCapped}
								rowCount={webRows}
								isDomain={showDns}
								scanId={webScanId}
								observedAt={webObservedAt}
								loading={extrasLoading}
								class="col-span-12 {panel}"
							/>
						</div>
					{/if}

					{#if showFindings || showPosture}
						<div class="grid grid-cols-12 gap-4">
							{#if showFindings && summary && vulnScanId}
								<FindingsCell
									risk={summary.risk}
									{vulns}
									scanId={vulnScanId}
									loading={extrasLoading}
									class="col-span-12 {panel} {showPosture ? 'lg:col-span-6 xl:col-span-8' : ''}"
								/>
							{/if}
							{#if showPosture}
								<PostureCell
									targetId={target.id}
									checks={intel.checks}
									sensitive={summary?.sensitive_services ?? 0}
									{servicesScanId}
									loading={detailLoading}
									class="col-span-12 {panel} {showFindings ? 'lg:col-span-6 xl:col-span-4' : ''}"
								/>
							{/if}
						</div>
					{/if}

					{#if compositionKeys.length}
						<h2 class="mt-2 text-base font-semibold tracking-tight">
							Infrastructure and related assets
						</h2>
						<div class="grid grid-cols-12 gap-4">
							{#each compositionKeys as key, i (key)}
								{@const cls = compositionSpans[i]}
								{#if key === 'hosting' && hosting && webScanId}
									<HostingCell
										{hosting}
										scanId={webScanId}
										onPick={pickHosting}
										class="{cls} {panel}"
									/>
								{:else if key === 'services' && servicesExposure}
									<ServicesCell
										exposure={servicesExposure}
										scanId={servicesScanId}
										class="{cls} {panel}"
									/>
								{:else if key === 'tech'}
									<TechCell {tech} scanId={webScanId} class="{cls} {panel}" />
								{:else if key === 'hygiene'}
									<HygieneCell {hygiene} scanId={webScanId} class="{cls} {panel}" />
								{:else if key === 'ai'}
									<AiCell {ai} scanId={servicesScanId} class="{cls} {panel}" />
								{:else if key === 'domain-posture'}
									<DomainPostureCell
										summary={posture}
										hosts={postureHosts}
										scanId={posture?.scan_id}
										class="{cls} {panel}"
									/>
								{:else if key === 'lookalikes' && lookalikes && projectsStore.activeProject}
									<LookalikeCell
										summary={lookalikes}
										projectId={projectsStore.activeProject.id}
										onChanged={fetchLookalikes}
										class="{cls} {panel}"
									/>
								{:else if key === 'infostealer' && stealer}
									<InfostealerCell targetId={target.id} report={stealer} class="{cls} {panel}" />
								{:else if key === 'mobile-apps' && apps}
									<MobileAppsCell targetId={target.id} report={apps} class="{cls} {panel}" />
								{:else if key === 'software'}
									<SoftwareCell {software} scanId={softwareScanId} class="{cls} {panel}" />
								{:else if key === 'certs' && certBuckets}
									<CertsCell
										buckets={certBuckets}
										expiringQuery={EXPIRING_FILTER}
										scanId={webScanId}
										class="{cls} {panel}"
									/>
								{:else if key === 'exposures'}
									<ExposuresCell page={exposures} scanId={webScanId} class="{cls} {panel}" />
								{/if}
							{/each}
						</div>
					{/if}

					<h2 class="mt-2 text-base font-semibold tracking-tight">Identity and monitoring</h2>
					<div class="grid grid-cols-12 gap-4">
						{#each identityKeys as key, i (key)}
							{@const cls = identitySpans[i]}
							{@const group = intel.rail.find((g) => g.key === key)}
							{#if group}
								<IdentityCell
									targetId={target.id}
									{group}
									loading={detailLoading}
									class="{cls} {panel}"
								/>
							{:else if key === 'programs'}
								<ProgramsCell {programs} class="{cls} {panel}" />
							{:else if key === 'monitoring' && summary}
								<MonitoringCell
									{summary}
									{enrichedAt}
									seedScans={target.seed_scans}
									onToggleSeeds={setSeedScans}
									newChecks={target.new_checks}
									onToggleNewChecks={setNewChecks}
									onRefresh={handleRefreshEnrichment}
									class="{cls} {panel}"
								/>
							{:else if key === 'seeds'}
								<SeedsCell targetId={target.id} class="{cls} {panel}" />
							{/if}
						{/each}
					</div>
				</div>
			</Tabs.Content>

			<Tabs.Content value="web-assets" class="mt-4">
				{#if webSeen}
					<TargetWebAssets targetId={target.id} onScan={handleScan} />
				{/if}
			</Tabs.Content>

			{#if showDns}
				<Tabs.Content value="dns" class="mt-4">
					<DnsTab
						host={detail?.dns?.host ?? target.target_value}
						lookup={detail?.dns ?? null}
						status={dnsStatus}
						error={detail?.dns_error ?? target.dns_error}
						loading={detailLoading}
						unloaded={detailFailed ? detailError : null}
						refreshing={!!refreshing.dns}
						{ipsScanId}
						onRefresh={() => refreshOne('dns')}
					/>
				</Tabs.Content>
			{/if}

			<Tabs.Content value="whois" class="mt-4">
				<WhoisTab
					targetValue={target.target_value}
					targetType={target.target_type}
					record={detail?.whois ?? null}
					status={whoisStatus}
					error={detail?.whois_error ?? target.whois_error}
					loading={detailLoading}
					unloaded={detailFailed ? detailError : null}
					refreshing={!!refreshing.whois}
					onRefresh={() => refreshOne('whois')}
				/>
			</Tabs.Content>

			{#if showBgp}
				<Tabs.Content value="bgp" class="mt-4">
					<BgpTab
						targetValue={target.target_value}
						targetType={target.target_type}
						bgp={detail?.bgp ?? null}
						status={bgpStatus}
						loading={detailLoading}
						unloaded={detailFailed ? detailError : null}
						refreshing={!!refreshing.bgp}
						onRefresh={() => refreshOne('bgp')}
					/>
				</Tabs.Content>
			{/if}

			{#if showStealer}
				<Tabs.Content value="infostealer" class="mt-4">
					<InfostealerTab
						targetId={target.id}
						domain={detail?.infostealer?.domain ?? target.target_value}
						report={stealer}
						status={stealerStatus}
						error={detail?.infostealer_error ?? target.infostealer_error}
						loading={detailLoading || (stealerLoading && !stealer)}
						unloaded={detailFailed ? detailError : null}
						refreshing={!!refreshing.infostealer}
						onRefresh={() => refreshOne('infostealer')}
					/>
				</Tabs.Content>
			{/if}

			{#if showApps}
				<Tabs.Content value={MOBILE_APPS_TAB} class="mt-4">
					{#if appsSeen}<MobileAppsTab
							target={target.target_value}
							report={apps}
							status={appsStatus}
							error={detail?.mobile_apps_error ?? target.mobile_apps_error}
							loading={detailLoading || (appsLoading && !apps)}
							unloaded={detailFailed ? detailError : null}
							refreshing={!!refreshing.mobile_apps}
							onRefresh={() => refreshOne('mobile_apps')}
						/>{/if}
				</Tabs.Content>
			{/if}

			{#if tabs.includes(CLOUD_STORAGE_TAB)}
				<Tabs.Content value={CLOUD_STORAGE_TAB} class="mt-4">
					<CloudStorageTab
						projectId={projectsStore.activeProject?.id ?? ''}
						targetId={target.id}
						active={activeTab === CLOUD_STORAGE_TAB}
						onTotal={(n) => {
							if (cloud) cloud.total = n;
						}}
					/>
				</Tabs.Content>
			{/if}

			<Tabs.Content value="notes" class="mt-4">
				<div class="overflow-hidden rounded-xl border bg-card">
					<NotePanel
						anchor={{ targetId: target.id }}
						filter={{ target_id: target.id }}
						onCount={(n) => (notesTotal = n)}
					/>
				</div>
			</Tabs.Content>
		</Tabs.Root>
	{/if}
</div>

{#if target}
	<GenerateReportDialog
		bind:open={reportOpen}
		projectId={target.project_id}
		targetId={target.id}
		subject={target.target_value}
	/>
	<LaunchDialog
		bind:open={showLaunchModal}
		targetId={target.id}
		onClose={() => {
			showLaunchModal = false;
			refreshAll();
			scansStore.refresh();
		}}
	/>

	<ConfirmDialog
		bind:open={cancelOpen}
		title="Cancel scan"
		description={CANCEL_SCAN_BODY}
		confirmLabel="Cancel scan"
		cancelLabel="Keep running"
		loadingLabel="Cancelling"
		destructive
		loading={cancelling}
		onOpenChange={(open) => (cancelOpen = open)}
		onConfirm={confirmCancel}
	/>

	<ConfirmDialog
		destructive
		confirmLabel="Delete"
		loadingLabel="Deleting"
		bind:open={showDeleteDialog}
		title="Delete target"
		description="Target {target.target_value} and its scans and findings are removed."
		loading={isDeleting}
		onOpenChange={(open) => (showDeleteDialog = open)}
		onConfirm={confirmDelete}
	/>
{/if}
