<script lang="ts">
	import { page } from '$app/state';
	import { onDestroy, untrack } from 'svelte';
	import { SvelteSet, SvelteURLSearchParams } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import BackLink from '$lib/components/back-link.svelte';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Globe from '@lucide/svelte/icons/globe';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Play from '@lucide/svelte/icons/play';
	import Ban from '@lucide/svelte/icons/ban';
	import Pause from '@lucide/svelte/icons/pause';
	import Copy from '@lucide/svelte/icons/copy';
	import FileText from '@lucide/svelte/icons/file-text';
	import FileDown from '@lucide/svelte/icons/file-down';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import GitCompareArrows from '@lucide/svelte/icons/git-compare-arrows';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import SearchX from '@lucide/svelte/icons/search-x';

	import { scansApi } from '$lib/api/scans';
	import { ApiError } from '$lib/api/client';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { exportsStore } from '$lib/stores/exports.svelte';
	import { BUNDLE } from '$lib/config/exports';
	import type { ExportRead } from '$lib/types/export';
	import { breadcrumbStore } from '$lib/stores/breadcrumbs.svelte';
	import { sseStore } from '$lib/stores/sse.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { engineCatalogStore } from '$lib/stores/engine-catalog.svelte';
	import { SCAN_EVENT_KIND, SSEChannel, SSEEventType } from '$lib/types/sse';
	import type { ScanEvent } from '$lib/types/sse';
	import { Button } from '$lib/components/ui/button';
	import { Badge } from '$lib/components/ui/badge';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import PanelSkeleton from '$lib/components/skeleton/panel-skeleton.svelte';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import type { TableColumn } from '$lib/components/scans/results/table/columns';
	import * as Tabs from '$lib/components/ui/tabs';
	import { Separator } from '$lib/components/ui/separator';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as Tooltip from '$lib/components/ui/tooltip';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Kbd } from '$lib/components/ui/kbd';
	import ScanStatusBadge from '$lib/components/scan-status-badge.svelte';
	import { queueLabel } from '$lib/config/scan-admission';
	import Hint from '$lib/components/hint.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import ScanOverview from '$lib/components/scans/results/scan-overview.svelte';
	import SourceIp from '$lib/components/scans/source-ip.svelte';
	import ScanTagList from '$lib/components/scans/scan-tag-list.svelte';
	import { scanTagsApi } from '$lib/api/scan-tags';
	import MetaLine from '$lib/components/meta-line.svelte';
	import WebAssetsTable from '$lib/components/scans/results/web-assets-table.svelte';
	import { holdsNew, withNew } from '$lib/components/scans/results/table/suggestions';
	import IpsTable from '$lib/components/scans/results/ips-table.svelte';
	import ServicesTable from '$lib/components/scans/results/services-table.svelte';
	import EndpointsTable from '$lib/components/scans/results/endpoints-table.svelte';
	import VulnerabilitiesTable from '$lib/components/scans/results/vulnerabilities-table.svelte';
	import SoftwareTable from '$lib/components/scans/results/software-table.svelte';
	import SecretsTable from '$lib/components/scans/results/secrets-table.svelte';
	import { formatShortDate, relativeTime } from '$lib/utilities/dates';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { writeSearch } from '$lib/utilities/url-history.svelte';
	import {
		durationLabel,
		isLiveStatus,
		isOpenStatus,
		scanStatusIcon,
		SCAN_STATUS_LABEL,
		SCAN_STATUS_TEXT,
		SCAN_POLL_MS,
		elapsedSeconds,
		elapsedText
	} from '$lib/utilities/scan-status';
	import { emptyQuery, type WebAssetQuery } from '$lib/utilities/scan-insights';
	import { emptyIpQuery, type IpQuery } from '$lib/utilities/ip-groups';
	import { emptyServiceQuery, type ServiceQuery } from '$lib/utilities/services';
	import { emptyEndpointQuery, type EndpointQuery } from '$lib/utilities/endpoints';
	import { emptyVulnQuery, type VulnQuery } from '$lib/utilities/vulns';
	import { targetTypeLabel } from '$lib/types/scan-engine';
	import { TARGET_TYPE_ICONS } from '$lib/config/icons';
	import { SURFACE, SURFACE_ORDER, SurfaceDimension, type SurfaceSpec } from '$lib/config/surface';
	import { NOTES_TAB, SCAN_TABS, SCAN_TAB_DEFS, type ScanTab } from '$lib/config/scan-tabs';
	import { scanTabs } from '$lib/stores/scan-tabs.svelte';
	import TabMenu from '$lib/components/scans/results/tab-menu.svelte';
	import { INTEREST_TAB } from '$lib/config/interest';
	import { CORRELATION_TAB } from '$lib/config/correlation';
	import { CLOUD_STORAGE_STAGE, CLOUD_STORAGE_TAB } from '$lib/config/cloud-storage';
	import CloudStorageTab from '$lib/components/cloud-storage/cloud-storage-tab.svelte';
	import CorrelationTab from '$lib/components/scans/results/correlation/correlation-tab.svelte';
	import NotePanel from '$lib/components/notes/note-panel.svelte';
	import InterestingTable from '$lib/components/scans/results/interesting/interesting-table.svelte';
	import { plannedStages, stageProgress } from '$lib/utilities/scan-progress';
	import type { TargetType } from '$lib/types/target';
	import { SCAN_COUNT_COLUMNS } from '$lib/types/scan';
	import type { ScanRead, ScanActivityRead } from '$lib/types/scan';
	import { ROUTES, routeLabels } from '$lib/config/routes';
	import { REFUSAL } from '$lib/config/compare';
	import GenerateReportDialog from '$lib/components/reports/generate-dialog.svelte';
	import { NOW_TICK_MS } from '$lib/constants';
	import { pageTitle } from '$lib/utilities/page-title';
	import { plural } from '$lib/utilities/strings';

	const HISTORY_SIZE = 12;

	const scanId = $derived(page.params.id ?? '');

	let scan = $state<ScanRead | null>(null);
	let activities = $state<ScanActivityRead[]>([]);
	let history = $state<ScanRead[]>([]);
	let historyLoaded = $state(false);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let missing = $state(false);
	let showRescan = $state(false);
	let cancelOpen = $state(false);
	let reportOpen = $state(false);
	let cancelling = $state(false);
	let pausing = $state(false);
	let resuming = $state(false);
	let headerEl = $state<HTMLElement | null>(null);
	let condensed = $state(false);
	let tabsHeight = $state(0);
	let tabViewport = $state<HTMLElement | null>(null);
	let tabsScrolled = $state(false);
	let refreshTimer: ReturnType<typeof setTimeout> | null = null;
	let now = $state(Date.now());
	const initialSearch = (key: string) => page.url.searchParams.get(key) ?? '';
	let webQuery = $state<WebAssetQuery>({ ...emptyQuery(), search: initialSearch('q') });
	let ipQuery = $state<IpQuery>({ ...emptyIpQuery(), search: initialSearch('ip_q') });
	let serviceQuery = $state<ServiceQuery>({
		...emptyServiceQuery(),
		search: initialSearch('svc_q')
	});
	let vulnQuery = $state<VulnQuery>({ ...emptyVulnQuery(), search: initialSearch('vuln_q') });
	let endpointQuery = $state<EndpointQuery>({
		...emptyEndpointQuery(),
		search: initialSearch('ep_q')
	});

	let resultTicks = $state<Record<string, number>>({});
	let liveTick = $derived(Object.values(resultTicks).reduce((a, b) => a + b, 0));

	function applyLiveCounts(counts: Record<string, number> | undefined) {
		if (!scan || !counts) return;
		for (const column of Object.values(SCAN_COUNT_COLUMNS)) {
			const value = counts[column];
			if (typeof value === 'number') scan[column] = value;
		}
	}

	function countsOf(run: ScanRead | null): Record<string, number> {
		if (!run) return {};
		return Object.fromEntries(
			Object.values(SCAN_COUNT_COLUMNS).map((c) => [c, (run[c] as number) ?? 0])
		);
	}

	function bumpChangedDimensions(before: Record<string, number>, after: ScanRead) {
		if (!Object.keys(before).length) return;
		for (const spec of SURFACE_ORDER) {
			if (!spec.countColumns.some((c) => before[c] !== ((after[c] as number) ?? 0))) continue;
			resultTicks[spec.key] = (resultTicks[spec.key] ?? 0) + 1;
			if (spec.key === SurfaceDimension.WEB_ASSETS)
				resultTicks[INTEREST_TAB] = (resultTicks[INTEREST_TAB] ?? 0) + 1;
		}
	}

	// the loading frame mirrors the tab strip and the active tab's table
	const LOADING_TABS = ['w-16', 'w-24', 'w-24', 'w-20', 'w-20', 'w-28', 'w-28', 'w-20'];
	const LOADING_LEAD: TableColumn[] = [
		{ key: 'name', label: '', width: 'min-w-0 flex-1', grow: true }
	];
	const LOADING_COLUMNS: TableColumn[] = [
		{ key: 'a', label: '', width: 'w-32' },
		{ key: 'b', label: '', width: 'w-24' },
		{ key: 'c', label: '', width: 'w-28' }
	];

	function resolveTab(v: string | null): ScanTab {
		return v && (SCAN_TABS as readonly string[]).includes(v) ? (v as ScanTab) : 'overview';
	}
	let activeTab = $state<ScanTab>(resolveTab(page.url.searchParams.get('tab')));

	// Keep the active tab clear of the 1.5rem edge fades.
	function revealActiveTab(view: HTMLElement) {
		const tab = view.querySelector<HTMLElement>('[role=tab][data-state=active]');
		if (!tab) return;
		const fade = 1.5 * parseFloat(getComputedStyle(document.documentElement).fontSize);
		const t = tab.getBoundingClientRect();
		const v = view.getBoundingClientRect();
		if (t.right > v.right - fade) view.scrollLeft += t.right - (v.right - fade);
		else if (t.left < v.left + fade) view.scrollLeft -= v.left + fade - t.left;
	}

	$effect(() => {
		const view = tabViewport;
		const list = view?.querySelector('[role=tablist]');
		if (!view || !list) return;
		const sync = () => (tabsScrolled = view.scrollLeft > 0);
		sync();
		view.addEventListener('scroll', sync, { passive: true });
		// Tab counts load after the strip renders and widen the tabs.
		const resize = new ResizeObserver(() => revealActiveTab(view));
		resize.observe(list);
		return () => {
			view.removeEventListener('scroll', sync);
			resize.disconnect();
		};
	});

	$effect(() => {
		void activeTab;
		const view = tabViewport;
		if (!view) return;
		const frame = requestAnimationFrame(() => revealActiveTab(view));
		return () => cancelAnimationFrame(frame);
	});

	function setTab(v: string, params: Record<string, string> = {}) {
		activeTab = v as ScanTab;
		try {
			const sp = new SvelteURLSearchParams(location.search);
			const before = sp.toString();
			sp.set('tab', v);
			for (const [k, value] of Object.entries(params)) {
				if (value) sp.set(k, value);
				else sp.delete(k);
			}
			writeSearch(sp, sp.toString() !== before);
		} catch {
			// ignore
		}
	}

	function applyFilter(search: string) {
		webQuery = { ...emptyQuery(), search };
		setTab('web-assets', { q: search });
	}

	function openTab(tab: string, filter?: string) {
		if (!filter) {
			setTab(tab);
			return;
		}
		if (tab === 'ips') {
			ipQuery = { ...emptyIpQuery(), search: filter };
			setTab('ips', { ip_q: filter });
			return;
		}
		if (tab === 'endpoints') {
			endpointQuery = { ...emptyEndpointQuery(), search: filter };
			setTab('endpoints', { ep_q: filter });
			return;
		}
		if (tab === 'services') {
			serviceQuery = { ...emptyServiceQuery(), search: filter };
			setTab('services', { svc_q: filter });
			return;
		}
		if (tab === 'vulnerabilities') {
			vulnQuery = { ...emptyVulnQuery(), search: filter };
			setTab('vulnerabilities', { vuln_q: filter });
			return;
		}
		applyFilter(filter);
	}

	const QUERY_TABS: Record<string, true> = {
		'web-assets': true,
		ips: true,
		services: true,
		endpoints: true,
		vulnerabilities: true
	};
	const NEW_PARAM: Record<string, string> = Object.fromEntries(
		SURFACE_ORDER.filter((spec) => spec.tab in QUERY_TABS).map((spec) => [
			spec.tab,
			spec.queryParam
		])
	);
	let activeSearch = $derived.by(() => {
		switch (activeTab) {
			case 'web-assets':
				return webQuery.search;
			case 'ips':
				return ipQuery.search;
			case 'services':
				return serviceQuery.search;
			case 'endpoints':
				return endpointQuery.search;
			case 'vulnerabilities':
				return vulnQuery.search;
			default:
				return '';
		}
	});
	let queryNewOnly = $derived.by(() => {
		switch (activeTab) {
			case 'web-assets':
				return webQuery.newOnly;
			case 'services':
				return serviceQuery.newOnly;
			case 'endpoints':
				return endpointQuery.newOnly;
			case 'vulnerabilities':
				return vulnQuery.newOnly;
			default:
				return false;
		}
	});
	let newOnly = $derived(holdsNew(activeSearch) || queryNewOnly);

	function toggleNew() {
		const off = newOnly;
		const search = withNew(activeSearch, !off);
		switch (activeTab) {
			case 'web-assets':
				webQuery = { ...webQuery, search, newOnly: off ? false : webQuery.newOnly };
				break;
			case 'ips':
				ipQuery = { ...ipQuery, search };
				break;
			case 'services':
				serviceQuery = { ...serviceQuery, search, newOnly: off ? false : serviceQuery.newOnly };
				break;
			case 'endpoints':
				endpointQuery = { ...endpointQuery, search, newOnly: off ? false : endpointQuery.newOnly };
				break;
			case 'vulnerabilities':
				vulnQuery = { ...vulnQuery, search, newOnly: off ? false : vulnQuery.newOnly };
				break;
			default:
				return;
		}
		setTab(activeTab, { [NEW_PARAM[activeTab]]: search });
	}

	let stripRun = $derived(
		scan && isLiveStatus(scan.status) ? liveScans.runFor(scan.id) : undefined
	);
	let stripProgress = $derived(
		scan ? stageProgress(scan, stripRun, plannedStages(scan, engineCatalogStore.stages)) : null
	);
	let stripElapsed = $derived(scan ? elapsedSeconds(scan, now) : null);

	function onKeydown(e: KeyboardEvent) {
		if (e.metaKey || e.ctrlKey || e.altKey) return;
		const t = e.target as HTMLElement | null;
		if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
		if (document.querySelector('[role=dialog]')) return;
		const n = Number(e.key);
		if (!(n >= 1 && n <= visibleTabs.length)) return;
		setTimeout(() => {
			if (!e.defaultPrevented) setTab(visibleTabs[n - 1].key);
		});
	}

	async function copyTarget() {
		if (!scan) return;
		const ok = await writeClipboard(scan.execution_config.target_value);
		if (ok) toast.success('Target copied');
	}

	$effect(() => {
		if (!scan || !isLiveStatus(scan.status)) return;
		const t = setInterval(() => (now = Date.now()), NOW_TICK_MS);
		return () => clearInterval(t);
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

	let live = $derived(!!scan && isLiveStatus(scan.status));
	let paused = $derived(scan?.status === 'paused');
	let unfinished = $derived(!!scan && isOpenStatus(scan.status));
	let runningStages = $derived(activities.filter((a) => a.status === 'running').length);
	let pauseNote = $derived(
		runningStages
			? `${plural(runningStages, 'running stage')} restart${runningStages === 1 ? 's' : ''} on resume.`
			: 'The scan stops before its next stage.'
	);
	let focused = $derived(scan?.scope === 'focused');
	let seedNoun = $derived(plural(scan?.seed_count ?? 0, 'asset'));
	let shouldPoll = $derived(live && !sseStore.isConnected);
	let TargetIcon = $derived(
		scan ? (TARGET_TYPE_ICONS[scan.execution_config.target_type as TargetType] ?? Globe) : Globe
	);
	let StatusIcon = $derived(scan ? scanStatusIcon(scan.status) : Globe);
	let previous = $derived.by<ScanRead | null>(() => {
		if (!scan) return null;
		const at = new Date(scan.started_at ?? scan.created_at).getTime();
		return (
			history.find(
				(s) =>
					s.id !== scan!.id &&
					s.status === 'completed' &&
					new Date(s.started_at ?? s.created_at).getTime() < at
			) ?? null
		);
	});
	let comparable = $derived.by<ScanRead | null>(() => {
		if (!scan || unfinished) return null;
		const at = new Date(scan.started_at ?? scan.created_at).getTime();
		return (
			history.find(
				(s) =>
					s.id !== scan!.id &&
					s.scope === scan!.scope &&
					s.staged !== false &&
					!isOpenStatus(s.status) &&
					new Date(s.started_at ?? s.created_at).getTime() < at
			) ?? null
		);
	});
	let compareReason = $derived.by<string>(() => {
		if (!scan || comparable) return '';
		if (unfinished) return REFUSAL.UNFINISHED;
		if (!historyLoaded) return '';
		return focused
			? REFUSAL.FOCUSED_AGAINST_FULL
			: `First run of ${scan.execution_config.target_value}. ${REFUSAL.NO_EARLIER_RUN}`;
	});
	let previousDuration = $derived.by<number | null>(() => {
		if (!scan) return null;
		const done = history.filter(
			(s) => s.id !== scan!.id && s.status === 'completed' && s.duration_seconds != null
		);
		return done.find((s) => s.engine_name === scan!.engine_name)?.duration_seconds ?? null;
	});
	let interestTotal = $state<number | null>(null);
	let correlationTotal = $state<number | null>(null);
	let ipsTotal = $state<number | null>(null);
	let servicesTotal = $state<number | null>(null);
	let endpointsTotal = $state<number | null>(null);
	let vulnsTotal = $state<number | null>(null);
	let notesTotal = $state<number | null>(null);
	let softwareTotal = $state<number | null>(null);
	let softwareCapped = $state(false);
	let softwareSearch = $state('');
	let secretsTotal = $state<number | null>(null);
	let secretSearch = $state('');
	let cloudTotal = $state<number | null>(null);
	let tabCounts = $derived<Record<ScanTab, number | null>>({
		overview: null,
		[INTEREST_TAB]: interestTotal,
		'web-assets': scan?.subdomains_found ?? 0,
		endpoints: endpointsTotal ?? scan?.endpoints_found ?? 0,
		services: servicesTotal ?? scan?.open_ports_found ?? 0,
		ips: ipsTotal ?? scan?.ips_found ?? 0,
		vulnerabilities: vulnsTotal ?? scan?.vulnerabilities_found ?? 0,
		software: softwareTotal,
		secrets: secretsTotal,
		[CLOUD_STORAGE_TAB]: cloudTotal,
		[CORRELATION_TAB]: correlationTotal,
		[NOTES_TAB]: notesTotal
	});
	let cloudPlanned = $derived(
		!!scan &&
			plannedStages(scan, engineCatalogStore.stages).some((st) => st.name === CLOUD_STORAGE_STAGE)
	);
	let plannedKinds = $derived(
		new Set(scan ? plannedStages(scan, engineCatalogStore.stages).flatMap((st) => st.produces) : [])
	);
	function dimensionOn(spec: SurfaceSpec): boolean {
		if (spec.countColumns.some((c) => ((scan?.[c] as number) ?? 0) > 0)) return true;
		return spec.kinds.some((k) => plannedKinds.has(k));
	}
	let defaultTabs = $derived(
		new Set(
			SCAN_TAB_DEFS.filter((t) => {
				if (t.key === 'overview' || t.key === NOTES_TAB) return true;
				if (t.key === CLOUD_STORAGE_TAB) return cloudPlanned || (cloudTotal ?? 0) > 0;
				if (t.key === CORRELATION_TAB) return (scan?.subdomains_found ?? 0) >= 2;
				if (t.key === INTEREST_TAB) return dimensionOn(SURFACE[SurfaceDimension.WEB_ASSETS]);
				const spec = SURFACE_ORDER.find((sp) => sp.tab === t.key);
				return !!spec && dimensionOn(spec);
			}).map((t) => t.key)
		)
	);
	let offered = new SvelteSet<string>();
	let offeredFor = $state('');
	$effect(() => {
		const id = scanId;
		const keys = [...defaultTabs];
		untrack(() => {
			if (offeredFor !== id) {
				offered.clear();
				offeredFor = id;
			}
			for (const k of keys) offered.add(k);
		});
	});
	function tabOn(key: ScanTab): boolean {
		return scanTabs.visible(key, defaultTabs.has(key) || offered.has(key));
	}
	let visibleTabs = $derived(SCAN_TAB_DEFS.filter((t) => t.key === activeTab || tabOn(t.key)));
	let tabMenuRows = $derived(
		SCAN_TAB_DEFS.map((t) => ({
			...t,
			defaultOn: defaultTabs.has(t.key) || offered.has(t.key),
			count: tabCounts[t.key]
		}))
	);
	function onTabToggle(key: ScanTab, visible: boolean) {
		if (!visible && key === activeTab) setTab('overview');
	}
	function tabSpec(tab: string): SurfaceSpec | undefined {
		if (tab === INTEREST_TAB || tab === CORRELATION_TAB)
			return SURFACE[SurfaceDimension.WEB_ASSETS];
		return SURFACE_ORDER.find((sp) => sp.tab === tab);
	}
	function notScanned(tab: string): boolean {
		const spec = tabSpec(tab);
		return !!spec && !dimensionOn(spec);
	}
	let surfaceLink = $derived.by(() => {
		const spec = SURFACE_ORDER.find((sp) => sp.tab === activeTab);
		if (!spec) return '';
		const search = {
			[SurfaceDimension.WEB_ASSETS]: webQuery.search,
			[SurfaceDimension.ENDPOINTS]: endpointQuery.search,
			[SurfaceDimension.SERVICES]: serviceQuery.search,
			[SurfaceDimension.IPS]: ipQuery.search,
			[SurfaceDimension.VULNERABILITIES]: vulnQuery.search,
			[SurfaceDimension.SOFTWARE]: softwareSearch,
			[SurfaceDimension.SECRETS]: secretSearch
		}[spec.key];
		return ROUTES.surface(spec.tab, search ? { [spec.queryParam]: search } : undefined);
	});
	let timing = $derived.by(() => {
		if (!scan) return '';
		if (scan.status === 'pending') return `created ${relativeTime(scan.created_at)}`;
		if (live)
			return `started ${relativeTime(scan.started_at)} · ${durationLabel(scan, now)} elapsed`;
		const end = scan.completed_at ? relativeTime(scan.completed_at) : relativeTime(scan.started_at);
		return `${end} · took ${durationLabel(scan, now)}`;
	});

	let lastScanId = page.params.id ?? '';
	// the search each key carried when the URL was last read
	const lastUrlSearch: Record<string, string> = {
		q: initialSearch('q'),
		ip_q: initialSearch('ip_q'),
		svc_q: initialSearch('svc_q'),
		ep_q: initialSearch('ep_q'),
		vuln_q: initialSearch('vuln_q')
	};
	$effect(() => {
		void page.url;
		const id = scanId;
		untrack(() => {
			const url = new URL(location.href);
			const changed = Boolean(id) && id !== lastScanId;
			if (changed) {
				lastScanId = id;
				resultTicks = {};
				history = [];
				historyLoaded = false;
			}
			const tab = resolveTab(url.searchParams.get('tab'));
			if (tab !== activeTab) activeTab = tab;
			const moved = (key: string): string | null => {
				const next = url.searchParams.get(key) ?? '';
				const was = lastUrlSearch[key];
				lastUrlSearch[key] = next;
				return changed || next !== was ? next : null;
			};
			const q = moved('q');
			if (q !== null && (changed || q !== webQuery.search))
				webQuery = { ...emptyQuery(), search: q };
			const ipQ = moved('ip_q');
			if (ipQ !== null && (changed || ipQ !== ipQuery.search))
				ipQuery = { ...emptyIpQuery(), search: ipQ };
			const svcQ = moved('svc_q');
			if (svcQ !== null && (changed || svcQ !== serviceQuery.search))
				serviceQuery = { ...emptyServiceQuery(), search: svcQ };
			const epQ = moved('ep_q');
			if (epQ !== null && (changed || epQ !== endpointQuery.search))
				endpointQuery = { ...emptyEndpointQuery(), search: epQ };
			const vulnQ = moved('vuln_q');
			if (vulnQ !== null && (changed || vulnQ !== vulnQuery.search))
				vulnQuery = { ...emptyVulnQuery(), search: vulnQ };
		});
	});

	async function loadPipeline(projectId: string) {
		const id = scanId;
		try {
			const rows = await scansApi.activities(id, projectId);
			if (id === scanId) activities = rows;
		} catch {}
	}

	async function loadHistory(projectId: string, targetId: string) {
		const id = scanId;
		try {
			const res = await scansApi.list(projectId, {
				target_id: targetId,
				size: HISTORY_SIZE,
				sort_by: 'started',
				sort_dir: 'desc'
			});
			if (id === scanId) history = res.items;
		} catch {
			// ignore
		} finally {
			if (id === scanId) historyLoaded = true;
		}
	}

	async function adoptProject(id: string, current: string): Promise<boolean> {
		for (const other of projectsStore.projects) {
			if (other.id === current) continue;
			try {
				await scansApi.get(id, other.id);
			} catch {
				continue;
			}
			if (id === scanId) projectsStore.setActiveProject(other);
			return true;
		}
		return false;
	}

	let lastStatus: string | null = null;
	async function load(silent = false) {
		const project = projectsStore.activeProject;
		const id = scanId;
		if (!project || !id) return;
		if (!silent) loading = true;
		error = null;
		missing = false;
		const before = countsOf(scan);
		let adopted = false;
		try {
			const next = await scansApi.get(id, project.id);
			if (id !== scanId) return;
			scan = next;
			bumpChangedDimensions(before, scan);
			if (!silent)
				breadcrumbStore.setTrail(scanId, [
					{ label: scan.execution_config.target_value, href: ROUTES.target(scan.target_id) },
					{
						label: `${scan.scope === 'focused' ? 'Focused scan' : 'Scan'} · ${formatShortDate(scan.started_at ?? scan.created_at)}`,
						href: ROUTES.scan(scanId)
					}
				]);
			const statusChanged = scan.status !== lastStatus;
			lastStatus = scan.status;
			await Promise.all([
				loadPipeline(project.id),
				statusChanged || !historyLoaded ? loadHistory(project.id, scan.target_id) : null
			]);
		} catch (e) {
			if (id !== scanId) return;
			if (!silent && e instanceof ApiError && e.status === 404) {
				adopted = scan?.id !== id && (await adoptProject(id, project.id));
				if (!adopted && id === scanId) missing = true;
				return;
			}
			if (!silent || scan?.id !== scanId)
				error = e instanceof Error ? e.message : 'Scan not loaded';
		} finally {
			if (!silent && !adopted && id === scanId) loading = false;
		}
	}

	function scheduleRefresh() {
		if (refreshTimer) return;
		refreshTimer = setTimeout(() => {
			refreshTimer = null;
			load(true);
		}, 600);
	}

	let tagging = $state(false);
	let tagNames = $derived((scan?.tags ?? []).map((t) => t.name));

	async function toggleTag(name: string, on: boolean) {
		const project = projectsStore.activeProject;
		if (!scan || !project || tagging) return;
		tagging = true;
		try {
			const [assigned] = await scanTagsApi.assign(
				project.id,
				[scan.id],
				on ? [name] : [],
				on ? [] : [name]
			);
			if (assigned && scan.id === assigned.scan_id) scan = { ...scan, tags: assigned.tags };
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Tags not saved');
		} finally {
			tagging = false;
		}
	}

	async function pause() {
		if (!scan || pausing) return;
		pausing = true;
		const updated = await liveScans.pause(scan);
		pausing = false;
		if (updated) {
			scan = { ...updated, tags: scan?.tags ?? updated.tags };
			toast.success('Scan paused');
			load(true);
		} else toast.error(liveScans.error ?? 'Scan not paused');
	}

	async function resume() {
		if (!scan || resuming) return;
		resuming = true;
		const updated = await liveScans.resume(scan);
		resuming = false;
		if (updated) {
			scan = { ...updated, tags: scan?.tags ?? updated.tags };
			toast.success('Scan resumed');
			load(true);
		} else toast.error(liveScans.error ?? 'Scan not resumed');
	}

	async function confirmCancel() {
		if (!scan) return;
		cancelling = true;
		const ok = await liveScans.cancel(scan);
		cancelling = false;
		if (ok) {
			cancelOpen = false;
			toast.success('Scan cancelled');
			load(true);
		} else toast.error('Scan not cancelled');
	}

	$effect(() => {
		const project = projectsStore.activeProject;
		const id = scanId;
		if (project && id) untrack(() => load());
	});

	$effect(() => {
		if (!engineCatalogStore.hasFetched) untrack(() => engineCatalogStore.fetch());
	});

	$effect(() => {
		const project = projectsStore.activeProject;
		const id = scanId;
		if (!project || !id) return;
		return sseStore.on<ScanEvent>(SSEChannel.project(project.id), SSEEventType.SCAN, (data) => {
			if (data.scan_id !== id) return;
			if (data.kind === SCAN_EVENT_KIND.RESULTS_FOUND) {
				applyLiveCounts(data.counts);
				const key = data.dimension ?? '';
				if (key) resultTicks[key] = (resultTicks[key] ?? 0) + 1;
				return;
			}
			if (data.kind === SCAN_EVENT_KIND.INTEREST_READY) {
				resultTicks[INTEREST_TAB] = (resultTicks[INTEREST_TAB] ?? 0) + 1;
				return;
			}
			scheduleRefresh();
		});
	});

	$effect(() => {
		if (!shouldPoll) return;
		const t = setInterval(() => load(true), SCAN_POLL_MS);
		return () => clearInterval(t);
	});

	onDestroy(() => {
		if (refreshTimer) clearTimeout(refreshTimer);
		if (scanId) breadcrumbStore.remove(scanId);
	});

	let projectId = $derived(projectsStore.activeProject?.id ?? '');
	let targetHref = $derived(scan ? ROUTES.target(scan.target_id) : ROUTES.scans);
	let reportsHref = $derived(scan ? ROUTES.reportsForScan(scan.id) : ROUTES.reports());
	let bundling = $state(false);

	async function exportEverything() {
		const project = projectsStore.activeProject?.id;
		if (!project || !scan) return;
		bundling = true;
		try {
			await exportsStore.create(
				project,
				{
					dimension: BUNDLE,
					scan_id: scan.id,
					export_format: 'csv'
				},
				(row: ExportRead) => {
					bundling = false;
					if (row.status !== 'completed') {
						toast.error(row.error || 'Export not written');
						return;
					}
					toast.success(`${row.row_count.toLocaleString()} rows exported`);
					window.location.href = exportsStore.downloadUrl(row.id);
				}
			);
			toast.success('Export started');
		} catch (e) {
			bundling = false;
			toast.error(e instanceof Error ? e.message : 'Export not started');
		}
	}
</script>

<svelte:head
	><title
		>{pageTitle(scan ? `${scan.execution_config.target_value} scan` : routeLabels.scans)}</title
	></svelte:head
>

<svelte:window onkeydown={onKeydown} />

<div class="flex w-full flex-col gap-6">
	<BackLink
		href={focused && scan?.parent_scan_id ? ROUTES.scan(scan.parent_scan_id) : targetHref}
		label={focused && scan?.parent_scan_id
			? 'Parent run'
			: (scan?.execution_config.target_value ?? routeLabels.scans)}
	/>

	{#if loading && !scan}
		<div class="flex flex-col gap-6" aria-busy="true">
			<div class="flex items-start justify-between gap-4">
				<div class="flex min-w-0 flex-1 items-start gap-3">
					<Skeleton class="size-10 shrink-0 rounded-lg" />
					<div class="flex min-w-0 flex-1 flex-col gap-2">
						<Skeleton class="h-6 w-full max-w-56" />
						<Skeleton class="h-4 w-full max-w-96" />
					</div>
				</div>
				<div class="hidden shrink-0 gap-2 sm:flex">
					<Skeleton class="h-8 w-24" />
					<Skeleton class="size-8" />
				</div>
			</div>
			<div class="-mx-6 flex border-b border-border px-6">
				{#each LOADING_TABS as width, i (i)}
					<div class="px-3 py-2.5"><Skeleton class="h-5 {width}" /></div>
				{/each}
			</div>
			{#if activeTab === 'overview'}
				<div class="flex flex-col gap-5">
					<div class="rounded-xl border bg-card p-5">
						<PanelSkeleton rows={2} stats meter />
					</div>
					{#each Array(2) as _, i (i)}
						<div class="rounded-xl border bg-card p-5"><PanelSkeleton rows={3} /></div>
					{/each}
				</div>
			{:else}
				<div class="pt-2">
					<div class="flex min-h-14 items-center gap-3 rounded-t-xl border bg-muted/30 px-4 py-2">
						<Skeleton class="size-8 shrink-0 rounded-lg" />
						<Skeleton class="h-4 w-full max-w-80" />
					</div>
					<div class="overflow-hidden rounded-b-xl border border-t-0 bg-card">
						<div class="flex border-b px-2">
							{#each LOADING_TABS.slice(0, 4) as width, i (i)}
								<div class="px-3 py-2.5"><Skeleton class="h-5 {width}" /></div>
							{/each}
						</div>
						<div class="flex flex-wrap items-center gap-2 border-b px-4 py-3">
							<Skeleton class="h-9 w-24" />
							<Skeleton class="h-9 w-24" />
							<Skeleton class="h-9 w-28" />
							<div class="ml-auto flex gap-2">
								{#each Array(4) as _, i (i)}
									<Skeleton class="size-9" />
								{/each}
							</div>
						</div>
						<TableSkeleton lead={LOADING_LEAD} columns={LOADING_COLUMNS} selectable />
					</div>
				</div>
			{/if}
		</div>
	{:else if error}
		<EmptyState icon={TriangleAlert} title="Scan not loaded" description={error}>
			<Button size="sm" variant="outline" onclick={() => load()}>Retry</Button>
		</EmptyState>
	{:else if missing}
		<EmptyState icon={SearchX} title="Scan not found">
			<Button size="sm" variant="outline" href={ROUTES.scans}>
				<ArrowLeft class="size-3.5" />
				{routeLabels.scans}
			</Button>
		</EmptyState>
	{:else if scan}
		<header bind:this={headerEl} class="flex flex-wrap items-start justify-between gap-4">
			<div class="flex min-w-0 items-start gap-3">
				<div
					class="flex size-10 shrink-0 items-center justify-center rounded-lg border border-border bg-muted/40"
				>
					<TargetIcon class="size-5 text-muted-foreground" />
				</div>
				<div class="min-w-0">
					<div class="flex flex-wrap items-center gap-2">
						<h1 class="font-mono text-2xl wrap-anywhere font-semibold tracking-tight">
							{scan.execution_config.target_value}
						</h1>
						<Badge variant="outline" class="font-normal text-muted-foreground">
							{targetTypeLabel(scan.execution_config.target_type)}
						</Badge>
					</div>
					<MetaLine class="mt-1.5 text-sm text-muted-foreground">
						<span class="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
							<ScanStatusBadge status={scan.status} class="h-5" />
							{#if scan.status === 'pending' && scan.queue_position != null}
								<span class="text-xs">{queueLabel(scan.queue_position)}</span>
							{/if}
							{#if focused}
								<Badge variant="info" class="h-5 font-normal">Focused</Badge>
							{/if}
							<span>{timing}</span>
						</span>
						<span>{scan.engine_name}</span>
						<span>{scan.context_name ?? 'engine defaults'}</span>
						{#if scan.status !== 'pending'}
							<span class="inline-flex min-w-0 items-center gap-1.5">
								<span>Source IP</span>
								<SourceIp {scan} />
							</span>
						{/if}
					</MetaLine>
					<div class="mt-2">
						<ScanTagList
							tags={tagNames}
							onToggle={toggleTag}
							disabled={tagging || !may(Feature.TARGETS)}
							linked
						/>
					</div>
				</div>
			</div>
			<div class="flex flex-wrap items-center gap-2">
				{#if live}
					{#if scan.status === 'running'}
						<GrantedControl feature={Feature.SCANS} hint={pauseNote}>
							{#snippet children({ denied, props })}
								<LoadingButton
									{...props}
									variant="outline"
									size="sm"
									class="gap-1.5"
									disabled={denied}
									loading={pausing}
									loadingLabel="Pausing"
									onclick={() => pause()}
								>
									<Pause class="size-3.5" />
									Pause
								</LoadingButton>
							{/snippet}
						</GrantedControl>
					{/if}
					{@render cancelButton()}
				{:else if paused}
					<GrantedControl feature={Feature.SCANS}>
						{#snippet children({ denied, props })}
							<LoadingButton
								{...props}
								size="sm"
								class="gap-1.5"
								disabled={denied}
								loading={resuming}
								loadingLabel="Resuming"
								onclick={() => resume()}
							>
								<Play class="size-3.5" />
								Resume
							</LoadingButton>
						{/snippet}
					</GrantedControl>
					{@render cancelButton()}
				{:else}
					{#if comparable}
						<Button
							variant="outline"
							size="sm"
							class="gap-1.5"
							href={ROUTES.compare(scan.id, comparable.id)}
						>
							<GitCompareArrows class="size-3.5" />
							Compare
						</Button>
					{:else if compareReason}
						<Hint text={compareReason}>
							{#snippet child(props)}
								<span {...props} class="inline-flex">
									<Button
										variant="outline"
										size="sm"
										class="gap-1.5"
										disabled
										aria-label="Compare. {compareReason}"
									>
										<GitCompareArrows class="size-3.5" />
										Compare
									</Button>
								</span>
							{/snippet}
						</Hint>
					{/if}
					<GrantedControl feature={Feature.REPORTING}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								variant="outline"
								size="sm"
								class="gap-1.5"
								disabled={denied}
								onclick={() => (reportOpen = true)}
							>
								<FileText class="size-3.5" />
								Report
							</Button>
						{/snippet}
					</GrantedControl>
					<GrantedControl feature={Feature.SCANS}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								size="sm"
								class="gap-1.5"
								disabled={denied}
								onclick={() => (showRescan = true)}
							>
								<Play class="size-3.5" />
								Rescan
							</Button>
						{/snippet}
					</GrantedControl>
				{/if}
				{#snippet cancelButton()}
					<GrantedControl feature={Feature.SCANS}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								variant="outline"
								size="sm"
								class="gap-1.5"
								disabled={denied}
								onclick={() => (cancelOpen = true)}
							>
								<Ban class="size-3.5" />
								Cancel
							</Button>
						{/snippet}
					</GrantedControl>
				{/snippet}
				<DropdownMenu.Root>
					<DropdownMenu.Trigger>
						{#snippet child({ props })}
							<Button {...props} variant="outline" size="icon-sm" aria-label="More actions">
								<Ellipsis class="size-4" />
							</Button>
						{/snippet}
					</DropdownMenu.Trigger>
					<DropdownMenu.Content align="end" class="w-48">
						<DropdownMenu.Item onclick={() => load()}>
							<RefreshCw class="size-4" />
							Refresh
						</DropdownMenu.Item>
						<DropdownMenu.Item onclick={copyTarget}>
							<Copy class="size-4" />
							Copy target
						</DropdownMenu.Item>
						{#if may(Feature.REPORTING)}
							<DropdownMenu.Item disabled={bundling} onclick={exportEverything}>
								<FileDown class="size-4" />
								Export all dimensions
							</DropdownMenu.Item>
							<DropdownMenu.Item>
								{#snippet child({ props })}
									<a {...props} href={reportsHref}>
										<FileText class="size-4" />
										Reports for this run
									</a>
								{/snippet}
							</DropdownMenu.Item>
						{/if}
						<DropdownMenu.Item>
							{#snippet child({ props })}
								<a {...props} href={targetHref}>
									<ExternalLink class="size-4" />
									Open target
								</a>
							{/snippet}
						</DropdownMenu.Item>
					</DropdownMenu.Content>
				</DropdownMenu.Root>
			</div>
		</header>

		{#if focused}
			<p class="rounded-md border border-info/30 bg-info/5 p-3 text-sm">
				<span class="font-medium">Focused scan.</span>
				<span class="text-muted-foreground">
					Counts cover the {seedNoun} it was seeded with. The target summary and dashboard read full runs
					only.
				</span>
			</p>
		{/if}

		{#if scan.error && scan.status === 'failed'}
			<p
				class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive"
			>
				{scan.error}
			</p>
		{/if}

		{#snippet unscanned(tab: string)}
			{@const spec = tabSpec(tab)}
			<EmptyState icon={spec?.icon} title="Not scanned" />
		{/snippet}

		{#snippet tabFailed(err: unknown, reset: () => void)}
			<EmptyState
				icon={TriangleAlert}
				title="Tab not rendered"
				description={err instanceof Error ? err.message : String(err)}
			>
				<Button size="sm" variant="outline" onclick={() => reset()}>Retry</Button>
			</EmptyState>
		{/snippet}

		<Tabs.Root value={activeTab} onValueChange={setTab} style="--scan-tabs-h: {tabsHeight}px">
			<div
				bind:clientHeight={tabsHeight}
				class="sticky top-0 z-30 -mx-6 border-b border-border bg-background/95 px-6 backdrop-blur supports-[backdrop-filter]:bg-background/80"
			>
				<div class="flex items-center gap-2">
					{#if condensed}
						<div
							class="hidden shrink-0 items-center gap-2 self-stretch border-r border-border pr-4 sm:flex"
						>
							<span class="font-mono text-sm">{scan.execution_config.target_value}</span>
							<StatusIcon
								class="size-3.5 {SCAN_STATUS_TEXT[scan.status]} {scan.status === 'running'
									? 'animate-spin'
									: ''}"
								aria-label={SCAN_STATUS_LABEL[scan.status]}
							/>
							{#if isLiveStatus(scan.status) && stripProgress}
								<span class="text-xs text-muted-foreground tabular-nums">
									{stripProgress.label} · {stripProgress.done} of {stripProgress.total}{#if stripElapsed != null}
										· {elapsedText(stripElapsed)}{/if}
								</span>
							{:else if !isOpenStatus(scan.status)}
								{#if may(Feature.SCANS)}
									<Button
										variant="ghost"
										size="sm"
										class="h-7 gap-1.5 text-xs"
										onclick={() => (showRescan = true)}
									>
										<Play class="size-3.5" /> Rescan
									</Button>
								{/if}
								{#if comparable}
									<Button
										variant="ghost"
										size="sm"
										class="h-7 gap-1.5 text-xs"
										href={ROUTES.compare(scan.id, comparable.id)}
									>
										<GitCompareArrows class="size-3.5" /> Compare
									</Button>
								{/if}
							{/if}
						</div>
					{/if}
					<ScrollArea
						orientation="horizontal"
						bind:viewportRef={tabViewport}
						class="min-w-0 flex-1 mask-r-from-[calc(100%-1.5rem)] {tabsScrolled
							? 'mask-l-from-[calc(100%-1.5rem)]'
							: ''}"
						scrollbarXClasses="h-1"
					>
						<Tabs.List variant="line" class="h-10 w-max justify-start pr-6">
							{#each visibleTabs as t, i (t.key)}
								{@const n = tabCounts[t.key]}
								<Tooltip.Root>
									<Tooltip.Trigger>
										{#snippet child({ props })}
											<Tabs.Trigger {...props} value={t.key} class="flex-none px-3">
												<t.icon class="hidden size-3.5 2xl:block" />
												{t.label}
												{#if n != null}
													<span class="text-xs text-muted-foreground tabular-nums"
														>{n.toLocaleString()}{t.key === 'software' && softwareCapped
															? '+'
															: ''}</span
													>
												{/if}
											</Tabs.Trigger>
										{/snippet}
									</Tooltip.Trigger>
									<Tooltip.Content side="bottom" class="flex items-center gap-1.5">
										{t.label}
										<Kbd>{i + 1}</Kbd>
									</Tooltip.Content>
								</Tooltip.Root>
							{/each}
						</Tabs.List>
					</ScrollArea>
					{#if activeTab in NEW_PARAM}
						<div class="flex h-5 items-stretch"><Separator orientation="vertical" /></div>
						<Hint text="Not recorded by an earlier scan of this target">
							{#snippet child(props)}
								<Button
									{...props}
									variant={newOnly ? 'secondary' : 'ghost'}
									size="sm"
									class="h-7 shrink-0 gap-1.5 text-xs"
									aria-pressed={newOnly}
									onclick={toggleNew}
								>
									New
								</Button>
							{/snippet}
						</Hint>
					{/if}
					<TabMenu rows={tabMenuRows} onToggle={onTabToggle} />
					{#if surfaceLink}
						<a
							href={surfaceLink}
							class="hidden shrink-0 items-center gap-1 py-2.5 pl-2 text-xs whitespace-nowrap text-muted-foreground hover:text-foreground sm:flex"
						>
							Across all targets
							<ArrowUpRight class="size-3.5" />
						</a>
					{/if}
				</div>
			</div>

			<Tabs.Content value="overview" class="mt-6">
				<svelte:boundary failed={tabFailed}>
					{#key scan.id}
						<ScanOverview
							{scan}
							scanId={scan.id}
							{projectId}
							{activities}
							{history}
							{historyLoaded}
							{previous}
							{previousDuration}
							{now}
							active={activeTab === 'overview'}
							revision={liveTick}
							onFilter={applyFilter}
							onTab={openTab}
							onRescan={may(Feature.SCANS) ? () => (showRescan = true) : undefined}
						/>
					{/key}
				</svelte:boundary>
			</Tabs.Content>

			<Tabs.Content value={INTEREST_TAB} class="mt-6">
				{#if notScanned(INTEREST_TAB)}
					{@render unscanned(INTEREST_TAB)}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<InterestingTable
								scanId={scan.id}
								{projectId}
								active={activeTab === INTEREST_TAB}
								revision={resultTicks[INTEREST_TAB] ?? 0}
								onTab={openTab}
								onTotal={(n) => (interestTotal = n)}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value={CLOUD_STORAGE_TAB} class="mt-6">
				<svelte:boundary failed={tabFailed}>
					{#key scan.id}
						<CloudStorageTab
							scanId={scan.id}
							{projectId}
							active={activeTab === CLOUD_STORAGE_TAB}
							revision={liveTick}
							onTotal={(n) => (cloudTotal = n)}
						/>
					{/key}
				</svelte:boundary>
			</Tabs.Content>

			<Tabs.Content value={CORRELATION_TAB} class="mt-6">
				{#if notScanned(CORRELATION_TAB)}
					{@render unscanned(CORRELATION_TAB)}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<CorrelationTab
								scanId={scan.id}
								{projectId}
								active={activeTab === CORRELATION_TAB}
								revision={resultTicks[SurfaceDimension.WEB_ASSETS] ?? 0}
								onTab={openTab}
								onTotal={(n) => (correlationTotal = n)}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value="web-assets" class="mt-6">
				{#if notScanned('web-assets')}
					{@render unscanned('web-assets')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<WebAssetsTable
								scanId={scan.id}
								census={scan.scope === 'full'}
								targetType={scan.execution_config.target_type}
								{projectId}
								apex={scan.execution_config.target_value}
								active={activeTab === 'web-assets'}
								revision={resultTicks[SurfaceDimension.WEB_ASSETS] ?? 0}
								onTab={openTab}
								bind:query={webQuery}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value="endpoints" class="mt-6">
				{#if notScanned('endpoints')}
					{@render unscanned('endpoints')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<EndpointsTable
								scanId={scan.id}
								{projectId}
								active={activeTab === 'endpoints'}
								revision={resultTicks[SurfaceDimension.ENDPOINTS] ?? 0}
								onTab={openTab}
								onScanTotal={(n) => (endpointsTotal = n)}
								bind:query={endpointQuery}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value="services" class="mt-6">
				{#if notScanned('services')}
					{@render unscanned('services')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<ServicesTable
								scanId={scan.id}
								census={scan.scope === 'full'}
								targetType={scan.execution_config.target_type}
								{projectId}
								active={activeTab === 'services'}
								revision={resultTicks[SurfaceDimension.SERVICES] ?? 0}
								onTab={openTab}
								onScanTotal={(n) => (servicesTotal = n)}
								bind:query={serviceQuery}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value="ips" class="mt-6">
				{#if notScanned('ips')}
					{@render unscanned('ips')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<IpsTable
								scanId={scan.id}
								targetType={scan.execution_config.target_type}
								{projectId}
								active={activeTab === 'ips'}
								revision={resultTicks[SurfaceDimension.IPS] ?? 0}
								onTab={openTab}
								onScanTotal={(n) => (ipsTotal = n)}
								bind:query={ipQuery}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value={NOTES_TAB} class="mt-6">
				<svelte:boundary failed={tabFailed}>
					{#key scan.id}
						<div class="overflow-hidden rounded-xl border bg-card">
							<NotePanel
								anchor={{ targetId: scan.target_id, scanId: scan.id }}
								filter={{ scan_id: scan.id }}
								onCount={(n) => (notesTotal = n)}
							/>
						</div>
					{/key}
				</svelte:boundary>
			</Tabs.Content>

			<Tabs.Content value="vulnerabilities" class="mt-6">
				{#if notScanned('vulnerabilities')}
					{@render unscanned('vulnerabilities')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<VulnerabilitiesTable
								scanId={scan.id}
								census={scan.scope === 'full'}
								targetType={scan.execution_config.target_type}
								active={activeTab === 'vulnerabilities'}
								revision={resultTicks[SurfaceDimension.VULNERABILITIES] ?? 0}
								onTab={openTab}
								onScanTotal={(n) => (vulnsTotal = n)}
								bind:query={vulnQuery}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value="software" class="mt-6">
				{#if notScanned('software')}
					{@render unscanned('software')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<SoftwareTable
								scanId={scan.id}
								projectId={scan.project_id}
								active={activeTab === 'software'}
								revision={resultTicks[SurfaceDimension.SOFTWARE] ?? 0}
								onScanTotal={(n, capped) => {
									softwareTotal = n;
									softwareCapped = capped;
								}}
								onSearch={(q) => (softwareSearch = q)}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>

			<Tabs.Content value="secrets" class="mt-6">
				{#if notScanned('secrets')}
					{@render unscanned('secrets')}
				{:else}
					<svelte:boundary failed={tabFailed}>
						{#key scan.id}
							<SecretsTable
								scanId={scan.id}
								projectId={scan.project_id}
								active={activeTab === 'secrets'}
								revision={resultTicks[SurfaceDimension.SECRETS] ?? 0}
								onScanTotal={(n) => (secretsTotal = n)}
								onSearch={(q) => (secretSearch = q)}
							/>
						{/key}
					</svelte:boundary>
				{/if}
			</Tabs.Content>
		</Tabs.Root>
	{/if}
</div>

{#if scan}
	<GenerateReportDialog
		bind:open={reportOpen}
		projectId={scan.project_id}
		scanId={scan.id}
		subject={scan.execution_config.target_value}
	/>
	<LaunchDialog
		bind:open={showRescan}
		targetId={scan.target_id}
		rerun={scan}
		onClose={() => (showRescan = false)}
	/>
	<ConfirmDialog
		bind:open={cancelOpen}
		title="Cancel scan"
		description="The scan is marked cancelled. Finished stages keep their results."
		confirmLabel="Cancel scan"
		cancelLabel="Keep running"
		destructive
		loading={cancelling}
		loadingLabel="Cancelling"
		onOpenChange={(o) => (cancelOpen = o)}
		onConfirm={confirmCancel}
	/>
{/if}
