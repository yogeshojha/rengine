<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { page as appPage } from '$app/state';
	import { goto } from '$app/navigation';
	import { onDestroy, untrack } from 'svelte';
	import { SvelteURLSearchParams } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import X from '@lucide/svelte/icons/x';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import SearchX from '@lucide/svelte/icons/search-x';
	import Globe from '@lucide/svelte/icons/globe';
	import Images from '@lucide/svelte/icons/images';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import MailCheck from '@lucide/svelte/icons/mail-check';
	import Settings2 from '@lucide/svelte/icons/settings-2';

	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import EmptyState from '$lib/components/empty-state.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';

	import QueryBar from './query-bar/query-bar.svelte';
	import FilterToolbar from './table/filter-toolbar.svelte';
	import ViewControls from './table/view-controls.svelte';
	import type { FacetSpec, SignalSpec } from './table/filter-toolbar';
	import { holdsNew, newSignal, overlaps, withNew } from './table/suggestions';
	import { createSuggestions } from './table/suggestions.svelte';
	import ViewToggle from './table/view-toggle.svelte';
	import ScansWindow from './table/scans-window.svelte';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import { Toggle } from '$lib/components/ui/toggle';
	import { querySchema } from '$lib/stores/query-schema.svelte';
	import Rows3 from '@lucide/svelte/icons/rows-3';
	import LayoutGrid from '@lucide/svelte/icons/layout-grid';
	import ChartGantt from '@lucide/svelte/icons/chart-gantt';
	import Image from '@lucide/svelte/icons/image';
	import Layers from '@lucide/svelte/icons/layers';
	import ListHeader from './table/list-header.svelte';
	import {
		inPopover,
		onControl,
		asDensity,
		DEFAULT_DENSITY,
		type Density,
		readPref,
		rowPadding,
		selectAllState,
		withTarget,
		writePref,
		fitColumns,
		trackWidth
	} from './table/columns';
	import { keyTaken, topLayer } from '$lib/utilities/layers';
	import AssetRow from './web-assets/asset-row.svelte';
	import AssetGallery from './web-assets/asset-gallery.svelte';
	import RenderGallery from './web-assets/render-gallery.svelte';
	import TimelineList from './web-assets/timeline-list.svelte';
	import RenderList from './web-assets/render-list.svelte';
	import CheckRail, { type RailBreakdown, type RailRow } from './web-assets/check-rail.svelte';
	import ResultsPagination from './table/results-pagination.svelte';
	import SelectionBar from './table/selection-bar.svelte';
	import RowSelectionBar from './table/row-selection-bar.svelte';
	import ProxySend from './endpoints/proxy-send.svelte';
	import { handoffToProxy } from './endpoints/proxy';
	import { connectors as connectorStore } from '$lib/stores/connectors.svelte';
	import { MAX_HANDOFF, type ActionKind } from '$lib/config/connectors';
	import RescanAction from './table/rescan-action.svelte';
	import { RowSelection } from './table/selection.svelte';
	import { RowCursor } from './table/row-cursor.svelte';
	import ShortcutsDialog, { type Shortcut } from '$lib/components/shortcuts-dialog.svelte';
	import GroupList from './table/group-list.svelte';
	import WebAssetDetailSheet from './web-asset-detail-sheet.svelte';
	import HostStructureDialog from './web-assets/host-structure-dialog.svelte';
	import {
		WEB_ASSET_COLUMNS,
		WEB_ASSET_LEAD_COLUMNS,
		DEFAULT_VISIBLE_COLUMNS
	} from './web-assets/columns';

	import { subdomainsApi } from '$lib/api/subdomains';
	import { servicesOn } from '$lib/utilities/service-lookup';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import { seedKindFor, selectionLabel, startRescan } from '$lib/utilities/rechecks';
	import { rechecks } from '$lib/stores/rechecks.svelte';
	import { SURFACE, SurfaceDimension, type ResultTab } from '$lib/config/surface';
	import {
		HYGIENE_NONE,
		HygieneTone,
		TONE_DOT,
		TONE_LABEL,
		hygieneBreakdown,
		hygieneShare,
		hygieneShareLabel,
		type HygieneRow
	} from '$lib/config/hygiene';
	import {
		POSTURE_NONE,
		PostureTone,
		hostBreakdown,
		share as postureShare,
		shareLabel as postureShareLabel,
		type PostureRow
	} from '$lib/config/domain-posture';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import { ROUTES } from '$lib/config/routes';
	import {
		DEFAULT_RENDER_SORT,
		DEFAULT_TIMELINE_SORT,
		DEFAULT_TIMELINE_WINDOW,
		FLAG_HELP,
		FLAG_LABELS,
		FLAG_ORDER,
		RENDER_FLAG_HELP,
		RENDER_FLAG_LABELS,
		RENDER_FLAG_ORDER,
		RENDER_SORTS,
		RENDERS_VIEW,
		TIMELINE_SORTS,
		TIMELINE_VIEW,
		TIMELINE_WINDOWS,
		type RenderFlag,
		type TimelineFlag
	} from '$lib/config/timeline';
	import type { RenderSearchResult, TimelineSearchResult } from '$lib/types/timeline';
	import type { RenderGroups, SubdomainRead } from '$lib/types/subdomain';
	import type { SeedPick, SeedSelection } from '$lib/types/recheck';
	import {
		hideLabel,
		excludeToken,
		appendTokens,
		appendToken,
		exactToken,
		activeFacetCount,
		emptyQuery,
		compileQuery,
		queryChips,
		STATUS_CLASS_TABS,
		WEB_ASSET_SORTS,
		type Facet,
		type HygieneSummary,
		type WebAssetQuery,
		type SubdomainFacetSet
	} from '$lib/utilities/scan-insights';
	import type { QueryError, QueryGroups, QueryLeads } from '$lib/types/asset-query';
	import { RESULTS_PAGE_SIZE, SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { afterPause } from '$lib/utilities/debounce';
	import { UrlSync, onPopSearch } from '$lib/utilities/url-history.svelte';
	import { LiveRefresh } from '$lib/utilities/live-results';
	import { TabCounts } from '$lib/utilities/tab-counts.svelte';

	interface Props {
		scanId: string;
		projectWide?: boolean;
		/** a census run offers the Timeline view */
		census?: boolean;
		targetType?: string;
		projectId: string;
		apex?: string;
		active?: boolean;
		revision?: number;
		query?: WebAssetQuery;
		onTab?: (tab: ResultTab, filter?: string) => void;
	}

	let {
		scanId,
		projectWide = false,
		census = true,
		targetType = '',
		projectId,
		apex = '',
		active = true,
		revision = 0,
		query = $bindable(emptyQuery()),
		onTab
	}: Props = $props();

	const SVC = SURFACE[SurfaceDimension.SERVICES];
	const VULN = SURFACE[SurfaceDimension.VULNERABILITIES];
	const EP = SURFACE[SurfaceDimension.ENDPOINTS];

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	let ready = $derived(Boolean(projectId) && (projectWide || Boolean(scanId)));

	const DEFAULT_SORT = { key: 'status', dir: 1 as const };
	const EMPTY_FACETS: SubdomainFacetSet = {
		status: [],
		tech: [],
		service: [],
		source: [],
		cert: [],
		hygiene: [],
		posture: []
	};

	const initial = appPage.url.searchParams;
	const initialSort = initial.get('sort')?.split(':') ?? [];
	let pendingAsset = initial.get('asset');

	let visiblePref = $state<string[] | null>(readPref(STORAGE_KEYS.webAssetsColumns, null));
	const timelineOffered = () => !projectWide && census && Boolean(scanId);
	const FLAG_TABS = [
		{ key: 'all', label: 'All' },
		...FLAG_ORDER.map((flag) => ({ key: flag, label: FLAG_LABELS[flag] }))
	];
	const RENDER_FLAG_TABS = [
		{ key: 'all', label: 'All' },
		...RENDER_FLAG_ORDER.map((flag) => ({ key: flag, label: RENDER_FLAG_LABELS[flag] }))
	];
	const STRIP_VIEWS = new Set([TIMELINE_VIEW, RENDERS_VIEW]);
	function viewFrom(raw: string | null): string {
		if (raw === 'gallery') return raw;
		if (raw && STRIP_VIEWS.has(raw) && timelineOffered()) return raw;
		return 'table';
	}
	function windowFrom(raw: string | null): number | null {
		const n = Number(raw);
		return (TIMELINE_WINDOWS as readonly number[]).includes(n) ? n : null;
	}
	function flagFrom(raw: string | null): TimelineFlag | null {
		return (FLAG_ORDER as string[]).includes(raw ?? '') ? (raw as TimelineFlag) : null;
	}
	function renderFlagFrom(raw: string | null): RenderFlag | null {
		return (RENDER_FLAG_ORDER as string[]).includes(raw ?? '') ? (raw as RenderFlag) : null;
	}
	let view = $state<string>(viewFrom(initial.get('view')));
	let strips = $derived(STRIP_VIEWS.has(view));
	let timelineWindow = $state<number>(
		windowFrom(initial.get('window')) ??
			readPref(STORAGE_KEYS.webAssetsTimelineWindow, DEFAULT_TIMELINE_WINDOW)
	);
	let timelineFlag = $state<TimelineFlag | null>(
		initial.get('view') === TIMELINE_VIEW ? flagFrom(initial.get('flag')) : null
	);
	let timeline = $state<TimelineSearchResult | null>(null);
	let renderFlag = $state<RenderFlag | null>(
		initial.get('view') === RENDERS_VIEW ? renderFlagFrom(initial.get('flag')) : null
	);
	let renders = $state<RenderSearchResult | null>(null);
	let density = $state<Density>(
		asDensity(readPref(STORAGE_KEYS.webAssetsDensity, DEFAULT_DENSITY))
	);
	let pageSize = $state<number>(readPref(STORAGE_KEYS.webAssetsPageSize, RESULTS_PAGE_SIZE));
	let onlyShots = $state(true);
	let groupRenders = $state(false);
	let renderSet = $state<RenderGroups | null>(null);
	let renderFailed = $state(false);
	let renderLoading = $state(false);
	let renderReq = 0;
	let sort = $state<{ key: string; dir: 1 | -1 }>(
		initialSort[0]
			? { key: initialSort[0], dir: initialSort[1] === 'desc' ? -1 : 1 }
			: initial.get('view') === TIMELINE_VIEW
				? { ...DEFAULT_TIMELINE_SORT }
				: initial.get('view') === RENDERS_VIEW
					? { ...DEFAULT_RENDER_SORT }
					: { ...DEFAULT_SORT }
	);
	let pageIndex = $state(Math.max(0, Number(initial.get('page') ?? 1) - 1));

	let items = $state<SubdomainRead[]>([]);
	let total = $state(0);
	let totalCapped = $state(false);
	let queryError = $state<QueryError | null>(null);
	let queryReady = $state(true);
	let loading = $state(true);
	let refreshing = $state(false);
	let errored = $state(false);
	let loadError = $state<string | null>(null);
	let facets = $state<SubdomainFacetSet>(EMPTY_FACETS);
	let facetsLoaded = $state(false);
	let hygiene = $state<HygieneSummary | null>(null);
	let posture = $state<HygieneSummary | null>(null);
	let insightsOpen = $state(false);
	let postureOpen = $state(false);
	let leadSet = $state<QueryLeads | null>(null);
	let groupBy = $state<string>(initial.get('group') ?? '');
	let groupSet = $state<QueryGroups | null>(null);
	let groupFailed = $state(false);
	let groupLoading = $state(false);
	let groupReq = 0;
	let facetsReq = 0;
	let hygieneReq = 0;
	let postureReq = 0;

	let selected = $state<SubdomainRead | null>(null);
	let drawerOpen = $state(false);
	let sheetFocus = $state<{ tab: string; pane?: string } | null>(null);
	let structureHost = $state<string | null>(null);
	let structureScanId = $state('');
	const rows = new RowCursor('data-row-index');
	let shortcutsOpen = $state(false);
	let queryBar = $state<ReturnType<typeof QueryBar> | null>(null);
	let pendingSelect: 'first' | 'last' | null = null;
	const selection = new RowSelection<SubdomainRead>();

	let scanTotal = $derived(facets.status.reduce((n, f) => n + f.count, 0));
	let pageCount = $derived(Math.max(1, Math.ceil(total / pageSize)));
	let selectedIndex = $derived(selected ? items.findIndex((s) => s.id === selected?.id) : -1);
	let visible = $derived(
		visiblePref ??
			(facets.service.length
				? DEFAULT_VISIBLE_COLUMNS
				: DEFAULT_VISIBLE_COLUMNS.filter((k) => k !== 'ports'))
	);
	let allColumns = $derived(withTarget(WEB_ASSET_COLUMNS, projectWide));
	let chosenColumns = $derived(
		allColumns.filter((c) => visible.includes(c.key) || c.key === 'target')
	);
	let tableWidth = $state(0);
	let shownColumns = $derived(fitColumns(chosenColumns, tableWidth, WEB_ASSET_LEAD_COLUMNS, true));
	let foldedColumns = $derived(
		chosenColumns.filter((c) => !shownColumns.includes(c)).map((c) => c.key)
	);
	let checkedCount = $derived(selection.countOn(items));
	let pickedCount = $derived(selection.size);
	let proxies = $derived(connectorStore.items);
	let proxyCatalog = $derived(connectorStore.catalog);
	$effect(() => {
		const id = projectId;
		if (!id || !seen) return;
		untrack(() => {
			void connectorStore.load(id);
			void connectorStore.loadCatalog();
		});
	});
	async function sendSelection(connectorId: string, kind: ActionKind) {
		const sent = await handoffToProxy({
			connectorId,
			projectId,
			scanId,
			body: { kind, host_ids: selection.ids().slice(0, MAX_HANDOFF) },
			connectors: proxies,
			catalog: proxyCatalog
		});
		if (sent) selection.clear();
		return sent;
	}
	let selectAllChecked = $derived(selectAllState(checkedCount, items.length));
	let filtered = $derived(activeFacetCount(query) > 0 || !!query.search);
	let chips = $derived(queryChips(query));
	const listFacet = (
		key: 'tech' | 'service' | 'cert' | 'hygiene' | 'posture' | 'source',
		label: string,
		list: Facet[],
		mono = false
	): FacetSpec => ({
		key,
		label,
		options: list,
		selected: query[key],
		onChange: (next) => setQuery({ ...query, [key]: next }),
		mono,
		loading: !facetsLoaded
	});
	let toolbarFacets = $derived.by((): FacetSpec[] =>
		[
			listFacet('tech', 'Tech', facets.tech),
			listFacet('service', 'Service', facets.service),
			listFacet('cert', 'Cert', facets.cert),
			listFacet('hygiene', 'Hygiene', facets.hygiene),
			listFacet('posture', 'Posture', facets.posture),
			listFacet('source', 'Found by', facets.source)
		].filter((f) => f.loading || f.options.length || f.selected.length)
	);
	let toolbarSignals = $derived.by((): SignalSpec[] => [
		newSignal(
			query.search,
			(search) => setQuery({ ...query, search, newOnly: false }),
			query.newOnly
		),
		{
			key: 'issues',
			label: 'Has issues',
			on: query.issuesOnly,
			onToggle: () => setQuery({ ...query, issuesOnly: !query.issuesOnly })
		},
		{
			key: 'nowaf',
			label: 'No WAF',
			on: query.waf === 'none',
			onToggle: () => setQuery({ ...query, waf: query.waf === 'none' ? 'any' : 'none' })
		},
		{
			key: 'nocdn',
			label: 'No CDN',
			on: query.cdn === 'no',
			onToggle: () => setQuery({ ...query, cdn: query.cdn === 'no' ? 'any' : 'no' })
		},
		{
			key: 'live',
			label: 'Live',
			on: query.liveOnly,
			onToggle: () => setQuery({ ...query, liveOnly: !query.liveOnly })
		},
		{
			key: 'screenshot',
			label: 'With screenshot',
			on: shotsOn,
			onToggle: () => setShots(!shotsOn),
			quiet: view === 'gallery'
		}
	]);
	const leadSuggestions = createSuggestions({
		leads: () => leadSet?.leads ?? [],
		search: () => query.search,
		onSearch: (search) => setQuery({ ...query, search }),
		overlapping: () =>
			overlaps([
				[/\btech:/, query.tech.length > 0],
				[/\bservice:|\bport:/, query.service.length > 0],
				[/\bcert/, query.cert.length > 0],
				[/\bhygiene:/, query.hygiene.length > 0],
				[/\bposture:/, query.posture.length > 0],
				[/\bsource:/, query.source.length > 0],
				[/\bis:cdn\b/, query.cdn !== 'any'],
				[/\bwaf/, query.waf !== 'any'],
				[/\bstatus:/, query.status.length > 0],
				[/\bis:new\b|\bseen:/, query.newOnly || holdsNew(query.search)]
			]),
		total: () => total,
		leadTotal: () => leadSet?.total ?? null,
		countable: () => !strips,
		ready: () => ready,
		scope: () => `${projectId}:${scanId}:${leadSig}`,
		count: (queries) => subdomainsApi.counts(projectId, scanId, queries, {}, leadFilter)
	});
	let toolbarExtras = $derived([
		...leadSuggestions.applied,
		...(query.cdn === 'yes'
			? [{ id: 'cdn', label: 'Behind CDN', onRemove: () => setQuery({ ...query, cdn: 'any' }) }]
			: []),
		...(query.waf === 'present'
			? [{ id: 'waf', label: 'WAF present', onRemove: () => setQuery({ ...query, waf: 'any' }) }]
			: [])
	]);
	function clearFilters() {
		setQuery({
			...emptyQuery(),
			search: withNew(leadSuggestions.cleared(), false),
			status: query.status
		});
	}
	let rowPad = $derived(rowPadding(density));
	let statusTab = $derived(
		query.status.length === 0 ? 'all' : query.status.length === 1 ? query.status[0] : ''
	);
	let hygieneTone = $derived<HygieneTone | null>(
		!hygiene || (hygiene.evaluated === 0 && hygiene.pending === 0)
			? null
			: hygiene.warning > 0
				? HygieneTone.WARNING
				: HygieneTone.INFO
	);
	let hygieneHeadline = $derived(
		hygieneTone === HygieneTone.WARNING ? (hygiene?.warning ?? 0) : (hygiene?.info ?? 0)
	);
	let postureTone = $derived<PostureTone | null>(
		!posture || (posture.evaluated === 0 && posture.pending === 0)
			? null
			: posture.warning > 0
				? PostureTone.WARNING
				: PostureTone.INFO
	);
	let postureHeadline = $derived(
		postureTone === PostureTone.WARNING ? (posture?.warning ?? 0) : (posture?.info ?? 0)
	);
	function railOf<T>(
		b: { warnings: T[]; infos: T[]; evaluated: number; pending: number },
		row: (r: T) => RailRow
	): RailBreakdown {
		return {
			warnings: b.warnings.map(row),
			infos: b.infos.map(row),
			evaluated: b.evaluated,
			pending: b.pending
		};
	}
	let hygieneRail = $derived(
		railOf(hygieneBreakdown(hygiene), (r: HygieneRow) => ({
			key: r.spec.key,
			label: r.spec.label,
			help: r.spec.help,
			failing: r.count.failing,
			share: hygieneShare(r),
			shareLabel: hygieneShareLabel(r)
		}))
	);
	let postureRail = $derived(
		railOf(hostBreakdown(posture), (r: PostureRow) => ({
			key: r.spec.key,
			label: r.spec.label,
			help: r.spec.help,
			failing: r.failing,
			share: postureShare(r),
			shareLabel: postureShareLabel(r)
		}))
	);
	const tabCounts = new TabCounts();
	let tabQuery = $derived({
		...(view === 'gallery' && onlyShots ? { ...query, hasScreenshot: true } : query),
		status: []
	});
	let tabFiltered = $derived(activeFacetCount(tabQuery) > 0 || !!tabQuery.search.trim());
	let statusCounts = $derived.by(() => {
		if (tabFiltered) return tabCounts.counts;
		if (!facetsLoaded) return null;
		const m: Record<string, number> = { all: scanTotal };
		for (const f of facets.status) m[f.value] = f.count;
		return m;
	});
	let statusCapped = $derived(tabFiltered ? tabCounts.capped : null);

	$effect(() => {
		if (visiblePref) writePref(STORAGE_KEYS.webAssetsColumns, visiblePref);
	});
	$effect(() => writePref(STORAGE_KEYS.webAssetsDensity, density));
	$effect(() => writePref(STORAGE_KEYS.webAssetsPageSize, pageSize));
	$effect(() => writePref(STORAGE_KEYS.webAssetsTimelineWindow, timelineWindow));
	let flagCounts = $derived.by(() => {
		const res = view === RENDERS_VIEW ? renders : timeline;
		return res && !res.error ? res.counts : null;
	});

	const initialSearch = initial.get('q');
	if (initialSearch) query = { ...query, search: initialSearch };

	let reqId = 0;
	let timer: ReturnType<typeof setTimeout> | null = null;
	let lastSig = '';
	let primed = false;

	function flushSearch() {
		if (timer) clearTimeout(timer);
		timer = null;
		void runSearch();
	}

	async function runSearch() {
		if (!queryReady) {
			syncLeads();
			return;
		}
		const q = view === 'gallery' && onlyShots ? { ...query, hasScreenshot: true } : query;
		const filter = compileQuery(q, sort.key, sort.dir, pageIndex * pageSize, pageSize);
		const sig = JSON.stringify({ ...filter, offset: 0 });
		if (sig !== lastSig && pageIndex !== 0 && !pendingSelect) {
			lastSig = sig;
			pageIndex = 0;
			return;
		}
		lastSig = sig;
		const my = ++reqId;
		loading = true;
		try {
			if (view === RENDERS_VIEW) {
				const res = await subdomainsApi.renderTimeline(projectId, scanId, {
					...filter,
					window: timelineWindow,
					flag: renderFlag
				});
				if (my !== reqId) return;
				renders = res;
				items = res.items.map((row) => row.host);
				total = res.total;
				totalCapped = false;
				queryError = res.error;
				errored = false;
				if (!res.error && filter.q) queryBar?.remember(filter.q);
				return;
			}
			if (view === TIMELINE_VIEW) {
				const res = await subdomainsApi.timeline(projectId, scanId, {
					...filter,
					window: timelineWindow,
					flag: timelineFlag
				});
				if (my !== reqId) return;
				timeline = res;
				items = res.items.map((row) => row.host);
				total = res.total;
				totalCapped = false;
				queryError = res.error;
				errored = false;
				if (!res.error && filter.q) queryBar?.remember(filter.q);
				return;
			}
			const res = await subdomainsApi.search(projectId, scanId, filter);
			if (my !== reqId) return;
			items = res.items;
			total = res.total;
			totalCapped = res.total_capped;
			queryError = res.error;
			errored = false;
			if (!res.error && filter.q) queryBar?.remember(filter.q);
			if (pendingSelect) {
				selected = pendingSelect === 'first' ? (items[0] ?? null) : (items.at(-1) ?? null);
				pendingSelect = null;
			} else if (pendingAsset) {
				const name = pendingAsset;
				pendingAsset = null;
				const hit = items.find((s) => s.name === name);
				if (hit) open(hit);
				else openHost(name);
			}
		} catch (e) {
			if (my === reqId) {
				items = [];
				total = 0;
				totalCapped = false;
				errored = true;
				loadError = e instanceof Error ? e.message : null;
			}
		} finally {
			if (my === reqId) {
				loading = false;
				syncLeads();
			}
		}
	}

	let exportFilters = $derived({
		...compileQuery(query, sort.key, sort.dir, 0, 1),
		q: query.search.trim() || null
	} as unknown as Record<string, unknown>);
	let leadFilter = $derived(
		compileQuery(
			view === 'gallery' && onlyShots
				? { ...query, search: '', hasScreenshot: true }
				: { ...query, search: '' },
			'name',
			1,
			0,
			1
		)
	);
	let leadSig = $derived(JSON.stringify(leadFilter));
	let leadFilterWithQuery = $derived({ ...leadFilter, q: query.search.trim() || null });
	let groupSig = $derived(groupBy ? JSON.stringify(leadFilterWithQuery) + groupBy : '');
	let loadedLeadSig = '';

	async function loadLeads() {
		const sig = leadSig;
		loadedLeadSig = sig;
		try {
			const res = await subdomainsApi.leads(projectId, scanId, leadFilter);
			if (leadSig === sig) leadSet = res.computed ? res : null;
		} catch {
			if (leadSig === sig) leadSet = null;
			loadedLeadSig = '';
		}
	}

	function syncLeads() {
		if (!active || loading || !ready) return;
		if (leadSig === loadedLeadSig) return;
		void loadLeads();
	}

	async function loadGroups() {
		if (!groupBy || !ready) {
			groupSet = null;
			return;
		}
		const my = ++groupReq;
		groupLoading = true;
		try {
			const res = await subdomainsApi.groups(projectId, scanId, groupBy, leadFilterWithQuery);
			if (my === groupReq) {
				groupSet = res;
				groupFailed = false;
			}
		} catch {
			if (my === groupReq) {
				groupSet = null;
				groupFailed = true;
			}
		} finally {
			if (my === groupReq) groupLoading = false;
		}
	}

	let renderSig = $derived(
		groupRenders && view === 'gallery' ? JSON.stringify(leadFilterWithQuery) : ''
	);

	async function loadRenders() {
		if (!renderSig || !ready) {
			renderSet = null;
			return;
		}
		const my = ++renderReq;
		renderLoading = true;
		try {
			const res = await subdomainsApi.renders(projectId, scanId, leadFilterWithQuery);
			if (my === renderReq) {
				renderSet = res;
				renderFailed = false;
			}
		} catch {
			if (my === renderReq) {
				renderSet = null;
				renderFailed = true;
			}
		} finally {
			if (my === renderReq) renderLoading = false;
		}
	}

	async function loadFacets() {
		if (!ready) return;
		const my = ++facetsReq;
		try {
			const res = await subdomainsApi.facets(projectId, scanId);
			if (my !== facetsReq) return;
			facets = res;
			facetsLoaded = true;
		} catch {
			if (my === facetsReq && !facetsLoaded) facets = EMPTY_FACETS;
		}
	}

	async function loadHygiene() {
		if (!ready) return;
		const my = ++hygieneReq;
		try {
			const res = await subdomainsApi.hygiene(projectId, scanId);
			if (my === hygieneReq) hygiene = res;
		} catch {
			if (my === hygieneReq) hygiene = null;
		}
	}

	async function loadPosture() {
		if (!ready) return;
		const my = ++postureReq;
		try {
			const res = await subdomainsApi.posture(projectId, scanId);
			if (my === postureReq) posture = res;
		} catch {
			if (my === postureReq) posture = null;
		}
	}

	async function refresh(quiet = false) {
		refreshing = !quiet;
		try {
			if (!quiet) loadedLeadSig = '';
			tabCounts.refresh();
			leadSuggestions.refresh();
			await Promise.all([runSearch(), loadFacets(), loadHygiene(), loadPosture(), loadGroups()]);
		} finally {
			if (!quiet) refreshing = false;
		}
	}

	let seen = $state(false);
	$effect(() => {
		if (active) seen = true;
	});

	const liveRefresh = new LiveRefresh(() => refresh(true));
	$effect(() => {
		liveRefresh.notify(revision, active);
	});
	onDestroy(() => liveRefresh.stop());
	onDestroy(() => tabCounts.clear());

	$effect(() => {
		const filter = compileQuery(tabQuery, 'name', 1, 0, 1);
		const key = `${projectId}|${scanId}|${JSON.stringify(filter)}`;
		const filtered = tabFiltered;
		const statusTabs = !strips;
		if (!ready || !seen || !queryReady) return;
		untrack(() => {
			if (filtered && statusTabs)
				tabCounts.track(key, () => subdomainsApi.tabs(projectId, scanId, filter));
			else tabCounts.clear();
		});
	});

	$effect(() => {
		void JSON.stringify(query);
		void sort.key;
		void sort.dir;
		void pageIndex;
		void pageSize;
		void view;
		void onlyShots;
		void timelineWindow;
		void timelineFlag;
		void renderFlag;
		void scanId;
		void projectId;
		void queryReady;
		if (!ready || !seen) return;
		if (timer) clearTimeout(timer);
		timer = setTimeout(runSearch, primed ? SEARCH_DEBOUNCE_MS : 0);
		primed = true;
		return () => {
			if (timer) clearTimeout(timer);
		};
	});

	$effect(() => {
		void scanId;
		void projectId;
		if (!seen) return;
		untrack(loadFacets);
		untrack(loadHygiene);
		untrack(loadPosture);
	});

	$effect(() => {
		void active;
		untrack(syncLeads);
	});

	$effect(() => {
		void groupSig;
		if (!groupBy) {
			groupSet = null;
			return;
		}
		return afterPause(loadGroups);
	});

	$effect(() => {
		void renderSig;
		if (!renderSig) {
			renderSet = null;
			return;
		}
		return afterPause(loadRenders);
	});

	function syncUrl() {
		try {
			const sp = new SvelteURLSearchParams(location.search);
			const set = (k: string, v: string | null) => (v ? sp.set(k, v) : sp.delete(k));
			set('q', query.search || null);
			set('view', view === 'table' ? null : view);
			set(
				'window',
				strips && timelineWindow !== DEFAULT_TIMELINE_WINDOW ? String(timelineWindow) : null
			);
			set(
				'flag',
				view === TIMELINE_VIEW ? timelineFlag : view === RENDERS_VIEW ? renderFlag : null
			);
			set('group', groupBy || null);
			set('page', pageIndex > 0 ? String(pageIndex + 1) : null);
			set(
				'sort',
				sort.key !== DEFAULT_SORT.key || sort.dir !== DEFAULT_SORT.dir
					? `${sort.key}:${sort.dir === 1 ? 'asc' : 'desc'}`
					: null
			);
			set('asset', drawerOpen && selected ? selected.name : null);
			urlSync.write(sp);
		} catch {
			// ignore
		}
	}
	const urlSync = new UrlSync(['q', 'group', 'view', 'window', 'flag']);

	function restoreUrl(sp: URLSearchParams) {
		const search = sp.get('q') ?? '';
		if (search !== query.search) query = { ...query, search };
		const group = sp.get('group') ?? '';
		if (group !== groupBy) groupBy = group;
		const nextView = viewFrom(sp.get('view'));
		if (nextView !== view) view = nextView;
		const nextWindow = windowFrom(sp.get('window')) ?? DEFAULT_TIMELINE_WINDOW;
		if (STRIP_VIEWS.has(nextView) && nextWindow !== timelineWindow) timelineWindow = nextWindow;
		const nextFlag = nextView === TIMELINE_VIEW ? flagFrom(sp.get('flag')) : null;
		if (nextFlag !== timelineFlag) timelineFlag = nextFlag;
		const nextRenderFlag = nextView === RENDERS_VIEW ? renderFlagFrom(sp.get('flag')) : null;
		if (nextRenderFlag !== renderFlag) renderFlag = nextRenderFlag;
		const [sortKey, sortDir] = sp.get('sort')?.split(':') ?? [];
		const nextSort = sortKey
			? { key: sortKey, dir: (sortDir === 'desc' ? -1 : 1) as 1 | -1 }
			: { ...DEFAULT_SORT };
		if (nextSort.key !== sort.key || nextSort.dir !== sort.dir) sort = nextSort;
		const nextPage = Math.max(0, Number(sp.get('page') ?? 1) - 1);
		if (nextPage !== pageIndex) pageIndex = nextPage;
		if (drawerOpen && !sp.get('asset')) drawerOpen = false;
	}
	$effect(() => onPopSearch(restoreUrl));
	$effect(() => {
		void query.search;
		void view;
		void timelineWindow;
		void timelineFlag;
		void renderFlag;
		void groupBy;
		void pageIndex;
		void sort.key;
		void sort.dir;
		void drawerOpen;
		void selected?.name;
		if (!active) return;
		untrack(syncUrl);
	});

	const EVIDENCE_TARGET: Record<string, { tab: string; pane?: string }> = {
		body: { tab: 'http', pane: 'response' },
		header: { tab: 'http', pane: 'headers' },
		redirect: { tab: 'http', pane: 'headers' },
		path: { tab: 'http', pane: 'response' }
	};

	function open(s: SubdomainRead) {
		selected = s;
		sheetFocus = null;
		drawerOpen = true;
	}
	function openEvidence(s: SubdomainRead, field: string) {
		selected = s;
		sheetFocus = EVIDENCE_TARGET[field] ?? { tab: 'overview' };
		drawerOpen = true;
	}
	async function openHost(name: string) {
		const hit = items.find((s) => s.name === name);
		if (hit) return open(hit);
		try {
			const res = await subdomainsApi.search(
				projectId,
				scanId,
				compileQuery({ ...emptyQuery(), search: exactToken('host', name) }, 'name', 1, 0, 5)
			);
			const exact = res.items.find((s) => s.name === name);
			if (exact) open(exact);
			else toast.error('Web asset not found');
		} catch {
			toast.error('Web asset not loaded');
		}
	}
	function step(dir: -1 | 1) {
		const next = selectedIndex + dir;
		if (next >= 0 && next < items.length) {
			selected = items[next];
			return;
		}
		if (dir === 1 && pageIndex < pageCount - 1) {
			pendingSelect = 'first';
			pageIndex += 1;
		} else if (dir === -1 && pageIndex > 0) {
			pendingSelect = 'last';
			pageIndex -= 1;
		}
	}
	function toggleSort(key: string) {
		sort = sort.key === key ? { key, dir: sort.dir === 1 ? -1 : 1 } : { key, dir: 1 };
		pageIndex = 0;
	}
	function pickOf(s: SubdomainRead): SeedPick {
		return { value: s.name, scan_id: s.scan_id };
	}
	function toggleCheck(id: string) {
		const row = items.find((s) => s.id === id);
		if (row) selection.toggle(row);
	}
	function toggleSelectAll() {
		selection.toggleAll(items);
	}
	function toggleCol(key: string) {
		visiblePref = visible.includes(key) ? visible.filter((k) => k !== key) : [...visible, key];
	}
	let hideOptions = $derived([
		{
			label: hideLabel(
				selection.rows().map((s) => s.name),
				WEB.nounPlural
			),
			tokens: () => selection.rows().map((s) => excludeToken('host', s.name))
		}
	]);

	function setQuery(q: WebAssetQuery) {
		query = q;
		pageIndex = 0;
	}
	let shotsOn = $derived(query.hasScreenshot || (view === 'gallery' && onlyShots));
	function setShots(next: boolean) {
		if (view !== 'gallery') return setQuery({ ...query, hasScreenshot: next });
		onlyShots = next;
		if (!next && query.hasScreenshot) setQuery({ ...query, hasScreenshot: false });
		else pageIndex = 0;
	}
	function setView(v: string) {
		if (v === view) return;
		const wasStrip = strips;
		view = v;
		pageIndex = 0;
		if (v !== 'table') groupBy = '';
		if (v === TIMELINE_VIEW && !TIMELINE_SORTS.some((s) => s.key === sort.key)) {
			sort = { ...DEFAULT_TIMELINE_SORT };
		} else if (v === RENDERS_VIEW && !RENDER_SORTS.some((s) => s.key === sort.key)) {
			sort = { ...DEFAULT_RENDER_SORT };
		} else if (wasStrip && !strips && !WEB_ASSET_SORTS.some((s) => s.key === sort.key)) {
			sort = { ...DEFAULT_SORT };
		}
	}
	function setFlag(key: string) {
		if (view === RENDERS_VIEW) renderFlag = key === 'all' ? null : (key as RenderFlag);
		else timelineFlag = key === 'all' ? null : (key as TimelineFlag);
		pageIndex = 0;
	}
	async function openAt(host: SubdomainRead, atScanId: string) {
		if (atScanId === host.scan_id) return open(host);
		try {
			const res = await subdomainsApi.search(
				projectId,
				atScanId,
				compileQuery({ ...emptyQuery(), search: exactToken('host', host.name) }, 'name', 1, 0, 5)
			);
			const hit = res.items.find((s) => s.name === host.name);
			if (!hit) {
				toast.error('Web asset not in that scan');
				return;
			}
			selected = hit;
			sheetFocus = null;
			drawerOpen = true;
		} catch {
			toast.error('Web asset not loaded');
		}
	}
	function openScanTimeline(id: string) {
		const params: Record<string, string> = { view };
		if (timelineWindow !== DEFAULT_TIMELINE_WINDOW) params.window = String(timelineWindow);
		const flag = view === TIMELINE_VIEW ? timelineFlag : view === RENDERS_VIEW ? renderFlag : null;
		if (flag) params.flag = flag;
		void goto(ROUTES.results(WEB.tab, id, params));
	}
	function toggleHygiene(key: string) {
		const on = query.hygiene.includes(key);
		setQuery({ ...query, hygiene: on ? query.hygiene.filter((k) => k !== key) : [key] });
	}
	function togglePosture(key: string) {
		const on = query.posture.includes(key);
		setQuery({ ...query, posture: on ? query.posture.filter((k) => k !== key) : [key] });
	}
	function openRail(rail: 'hygiene' | 'posture') {
		if (rail === 'hygiene') {
			insightsOpen = !insightsOpen;
			if (insightsOpen) postureOpen = false;
		} else {
			postureOpen = !postureOpen;
			if (postureOpen) insightsOpen = false;
		}
	}
	function setStatusTab(key: string) {
		setQuery({ ...query, status: key === 'all' ? [] : [key] });
	}
	function statusCountClass(key: string, n: number): string {
		if (n === 0) return 'text-muted-foreground';
		if (key === '5xx') return 'text-destructive';
		return 'text-muted-foreground';
	}
	function drillGroup(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		groupBy = '';
	}
	function applyDsl(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		drawerOpen = false;
	}
	function showServices(host: string, port: number) {
		drawerOpen = false;
		syncUrl();
		onTab?.(SVC.tab, `${exactToken('host', host)} port:${port}`);
	}
	function showVulns(filter: string) {
		drawerOpen = false;
		syncUrl();
		onTab?.(VULN.tab, filter);
	}
	function hostsWithTitle(title: string): Promise<string[]> {
		return subdomainsApi
			.search(
				projectId,
				scanId,
				compileQuery({ ...emptyQuery(), search: exactToken('title', title) }, 'name', 1, 0, 50)
			)
			.then((r) => r.items.map((i) => i.name));
	}
	function hostsWithRender(hash: string): Promise<string[]> {
		return subdomainsApi
			.search(
				projectId,
				scanId,
				compileQuery({ ...emptyQuery(), search: `screenshot:${hash}` }, 'name', 1, 0, 50)
			)
			.then((r) => r.items.map((i) => i.name));
	}
	let rescanBusy = $state(false);

	$effect(() => {
		if (!active || !projectId) return;
		void rechecks.loadSchema();
		if (projectWide || !scanId) return;
		const id = scanId;
		untrack(() => rechecks.watch(id, projectId));
		return () => rechecks.unwatch(id);
	});

	$effect(() => {
		if (!active || !projectId || !projectWide) return;
		return rechecks.watchRescans(projectId);
	});

	function selectionOf(picks: SeedPick[]): SeedSelection {
		return { dimension: SurfaceDimension.WEB_ASSETS, picks };
	}

	function queryLabel(): string {
		return selectionLabel(
			query.search,
			chips.map((c) => c.label)
		);
	}

	function querySelection(): SeedSelection {
		const {
			limit: _l,
			offset: _o,
			sort: _s,
			order: _d,
			...filter
		} = compileQuery(query, 'name', 1, 0, 1);
		return {
			dimension: SurfaceDimension.WEB_ASSETS,
			query: { filter, scan_ids: scanId ? [scanId] : [] }
		};
	}

	async function rescan(sel: SeedSelection) {
		if (rescanBusy) return;
		rescanBusy = true;
		try {
			if (await startRescan(projectId, sel)) selection.clear();
		} finally {
			rescanBusy = false;
		}
	}

	async function rescanSelection() {
		const picks = selection.rows().map(pickOf);
		if (picks.length) return await rescan(selectionOf(picks));
		const row = rows.index >= 0 ? items[rows.index] : null;
		if (row) await rescan(selectionOf([pickOf(row)]));
	}

	async function rescanAllMatching() {
		await rescan(querySelection());
	}

	const SHORTCUTS: Shortcut[] = [
		['j / k', `Move between ${WEB.nounPlural}, also in the open sheet`],
		['Enter', `Open the ${WEB.noun}`],
		['r', 'Rescan the checked or highlighted rows'],
		['/', 'Search'],
		['Esc', 'Clear the highlight']
	];

	$effect(() => {
		if (drawerOpen) rows.follow(selectedIndex);
	});

	function onKey(e: KeyboardEvent) {
		if (!active || e.metaKey || e.ctrlKey || e.altKey) return;
		if (keyTaken(e.target) || drawerOpen || topLayer() || inPopover(e.target)) return;
		if (e.key === '?') {
			e.preventDefault();
			shortcutsOpen = true;
			return;
		}
		if (view === 'gallery' || !items.length) return;
		if (e.key === 'Enter' && onControl(e.target, '[data-row-index]')) return;
		if (rows.keys(e, items.length, (i) => open(items[i]))) return;
		if (e.key === 'r') {
			e.preventDefault();
			rescanSelection();
		}
	}

	let rescanOptionsFor = $state<SeedSelection | null>(null);

	function openRescanOptions() {
		const picks = selection.rows().map(pickOf);
		if (picks.length) rescanOptionsFor = selectionOf(picks);
	}

	function openRescanAllOptions() {
		rescanOptionsFor = querySelection();
	}

	let barH = $state(0);
	let scrollRef = $state<HTMLElement | null>(null);
</script>

<svelte:window onkeydown={onKey} />

<div
	class="z-20 bg-background md:sticky md:top-[var(--scan-tabs-h,0px)] md:pt-2"
	bind:clientHeight={barH}
>
	<QueryBar
		bind:this={queryBar}
		{active}
		store={querySchema}
		recentsKey={SURFACE[SurfaceDimension.WEB_ASSETS].recentsKey}
		hint="status:>=500 not is:cdn"
		value={query.search}
		facets={facets as unknown as Record<string, Facet[]>}
		busy={loading && !!query.search}
		{leadSet}
		total={errored ? null : total}
		capped={totalCapped}
		serverError={queryError}
		onReady={(value) => (queryReady = value)}
		onChange={(v) => setQuery({ ...query, search: v })}
		onSubmit={flushSearch}
	>
		{#snippet actions()}
			{#if hygieneTone}
				<Button
					variant="ghost"
					size="sm"
					class="gap-1.5 px-2 {insightsOpen
						? 'bg-muted text-foreground'
						: 'text-muted-foreground hover:text-foreground'}"
					aria-label="Web hygiene"
					aria-pressed={insightsOpen}
					onclick={() => openRail('hygiene')}
				>
					<ShieldCheck class="size-4" />
					<span class="@max-4xl/query:hidden">Hygiene</span>
					{#if hygieneHeadline > 0}
						<span
							class="size-1.5 rounded-full @max-4xl/query:hidden {TONE_DOT[hygieneTone]}"
							aria-hidden="true"
						></span>
						<span class="tabular-nums @max-4xl/query:hidden"
							>{hygieneHeadline.toLocaleString()}</span
						>
					{/if}
				</Button>
			{/if}
			{#if postureTone}
				<Button
					variant="ghost"
					size="sm"
					class="gap-1.5 px-2 {postureOpen
						? 'bg-muted text-foreground'
						: 'text-muted-foreground hover:text-foreground'}"
					aria-label="Domain posture"
					aria-pressed={postureOpen}
					onclick={() => openRail('posture')}
				>
					<MailCheck class="size-4" />
					<span class="@max-4xl/query:hidden">Posture</span>
					{#if postureHeadline > 0}
						<span
							class="size-1.5 rounded-full @max-4xl/query:hidden {TONE_DOT[postureTone]}"
							aria-hidden="true"
						></span>
						<span class="tabular-nums @max-4xl/query:hidden"
							>{postureHeadline.toLocaleString()}</span
						>
					{/if}
				</Button>
			{/if}
		{/snippet}
	</QueryBar>
</div>

<Card.Root
	class="gap-0 overflow-clip rounded-t-none border-t-0 py-0"
	{@attach trackWidth((w) => (tableWidth = w))}
>
	<div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b pt-2 pr-3 pl-2 sm:pt-0">
		<div class="order-last min-w-0 grow basis-full sm:order-none sm:basis-0">
			{#if strips}
				<CountTabs
					tabs={view === RENDERS_VIEW ? RENDER_FLAG_TABS : FLAG_TABS}
					value={(view === RENDERS_VIEW ? renderFlag : timelineFlag) ?? 'all'}
					counts={flagCounts}
					onChange={setFlag}
				/>
			{:else}
				<CountTabs
					tabs={STATUS_CLASS_TABS}
					value={statusTab}
					counts={statusCounts}
					capped={statusCapped}
					countClass={statusCountClass}
					onChange={setStatusTab}
				/>
			{/if}
		</div>
		<ToggleGroup.Root
			type="single"
			variant="outline"
			size="sm"
			class="shrink-0"
			value={view}
			onValueChange={(v) => v && setView(v)}
			aria-label="View"
		>
			<ViewToggle value="table" icon={Rows3} label="List view" />
			<ViewToggle value="gallery" icon={LayoutGrid} label="Gallery view" />
			{#if timelineOffered()}
				<ViewToggle value={TIMELINE_VIEW} icon={ChartGantt} label="Timeline view" />
				<ViewToggle value={RENDERS_VIEW} icon={Images} label="Screenshots view" />
			{/if}
		</ToggleGroup.Root>
	</div>

	<FilterToolbar
		facets={toolbarFacets}
		signals={toolbarSignals}
		extras={toolbarExtras}
		suggestions={leadSuggestions.list}
		onSuggest={leadSuggestions.apply}
		onClear={clearFilters}
	>
		{#snippet tools()}
			<ViewControls
				dimension={SurfaceDimension.WEB_ASSETS}
				dimensions={querySchema.schema.group_dimensions}
				{groupBy}
				onGroupBy={(key) => (groupBy = key)}
				sorts={view === TIMELINE_VIEW
					? TIMELINE_SORTS
					: view === RENDERS_VIEW
						? RENDER_SORTS
						: WEB_ASSET_SORTS}
				sortKey={sort.key}
				sortDir={sort.dir}
				onSort={toggleSort}
				columns={WEB_ASSET_COLUMNS}
				{visible}
				folded={foldedColumns}
				onToggleColumn={toggleCol}
				{density}
				onDensity={(d) => (density = d)}
				{refreshing}
				onRefresh={refresh}
				{projectId}
				{scanId}
				{exportFilters}
				showColumns={view === 'table'}
				showGroupBy={view === 'table'}
				onShortcuts={() => (shortcutsOpen = true)}
			/>
		{/snippet}
	</FilterToolbar>

	{#if view === 'gallery' || strips}
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2 border-b px-3 py-2">
			{#if view === 'gallery'}
				<Toggle
					pressed={shotsOn}
					onPressedChange={setShots}
					variant="outline"
					size="sm"
					class="gap-2 text-xs font-normal"
					aria-label="Only web assets with a screenshot"
				>
					<Image class="size-3.5" />
					With screenshot
				</Toggle>
				<Toggle
					pressed={groupRenders}
					onPressedChange={(v) => (groupRenders = v)}
					variant="outline"
					size="sm"
					class="gap-2 text-xs font-normal"
					aria-label="Group web assets that show the same screenshot"
				>
					<Layers class="size-3.5" />
					Group identical
				</Toggle>
			{/if}
			{#if strips}
				<ScansWindow
					value={timelineWindow}
					onChange={(n) => {
						timelineWindow = n;
						pageIndex = 0;
					}}
				/>
			{/if}
		</div>
	{/if}

	{#if !groupBy && !strips}
		<SelectionBar
			noun={WEB.noun}
			nounPlural={WEB.nounPlural}
			{total}
			{totalCapped}
			maxAssets={rechecks.schema?.max_assets ?? 0}
			queryActive={Boolean(query.search.trim()) || chips.length > 0}
			query={queryLabel()}
			busy={rescanBusy}
			onRescanAll={rescanAllMatching}
			onRescanAllOptions={openRescanAllOptions}
		/>
	{/if}

	<div class="flex min-w-0 flex-col md:flex-row">
		<div class="min-w-0 flex-1">
			{#if loading && items.length === 0 && !groupBy}
				<ScrollArea orientation="horizontal">
					<TableSkeleton
						lead={WEB_ASSET_LEAD_COLUMNS}
						columns={shownColumns}
						{density}
						selectable
					/>
				</ScrollArea>
			{:else if errored}
				<EmptyState
					icon={TriangleAlert}
					title="Web assets not loaded"
					description={loadError ?? undefined}
					class="rounded-none border-0 bg-transparent py-16"
				>
					<Button size="sm" variant="outline" onclick={() => refresh()}>Retry</Button>
				</EmptyState>
			{:else if groupBy}
				<GroupList
					set={groupSet}
					failed={groupFailed}
					onRetry={loadGroups}
					dimensions={querySchema.schema.group_dimensions}
					noun={querySchema.schema.noun}
					nounPlural={querySchema.schema.noun_plural}
					loading={groupLoading}
					onPick={drillGroup}
				/>
			{:else if items.length === 0}
				{#if queryError}
					<EmptyState
						icon={SearchX}
						title="Query did not run"
						description={queryError.message}
						class="rounded-none border-0 bg-transparent py-16"
					/>
				{:else if view === TIMELINE_VIEW && timelineFlag}
					<EmptyState
						icon={SearchX}
						title="No web assets match"
						description={FLAG_HELP[timelineFlag]}
						class="rounded-none border-0 bg-transparent py-16"
					>
						<Button size="sm" variant="outline" onclick={() => setFlag('all')}>
							<X class="h-4 w-4" /> Clear filter
						</Button>
					</EmptyState>
				{:else if view === RENDERS_VIEW && renderFlag}
					<EmptyState
						icon={SearchX}
						title="No web assets match"
						description={RENDER_FLAG_HELP[renderFlag]}
						class="rounded-none border-0 bg-transparent py-16"
					>
						<Button size="sm" variant="outline" onclick={() => setFlag('all')}>
							<X class="h-4 w-4" /> Clear filter
						</Button>
					</EmptyState>
				{:else if filtered || (view === 'gallery' && onlyShots)}
					<EmptyState
						icon={SearchX}
						title="No web assets match"
						class="rounded-none border-0 bg-transparent py-16"
					>
						<Button size="sm" variant="outline" onclick={() => setQuery(emptyQuery())}>
							<X class="h-4 w-4" /> Clear filters
						</Button>
					</EmptyState>
				{:else if view === RENDERS_VIEW}
					<EmptyState
						icon={Images}
						title="No screenshots in this window"
						class="rounded-none border-0 bg-transparent py-16"
					/>
				{:else}
					<EmptyState
						icon={Globe}
						title={projectWide ? 'No web assets' : 'No web assets in this scan'}
						class="rounded-none border-0 bg-transparent py-16"
					/>
				{/if}
			{:else if view === TIMELINE_VIEW && timeline}
				<TimelineList
					result={timeline}
					{loading}
					{apex}
					selectedId={drawerOpen ? (selected?.id ?? null) : null}
					focusedIndex={rows.index}
					pad={rowPad}
					flag={timelineFlag}
					sortKey={sort.key}
					sortDir={sort.dir}
					onSort={toggleSort}
					onOpen={open}
					onOpenAt={openAt}
					onOpenScan={openScanTimeline}
					onQuery={applyDsl}
					onGone={() => setFlag('gone')}
					track={rows.track}
				/>
			{:else if view === RENDERS_VIEW && renders}
				<RenderList
					result={renders}
					{loading}
					{apex}
					selectedId={drawerOpen ? (selected?.id ?? null) : null}
					focusedIndex={rows.index}
					pad={rowPad}
					flag={renderFlag}
					sortKey={sort.key}
					sortDir={sort.dir}
					onSort={toggleSort}
					onOpen={open}
					onOpenAt={openAt}
					onOpenScan={openScanTimeline}
					onFlag={setFlag}
					track={rows.track}
				/>
			{:else if view === 'gallery' && groupRenders}
				<RenderGallery
					data={renderSet}
					loading={renderLoading}
					failed={renderFailed}
					onRetry={loadRenders}
					onFilter={(token) => setQuery({ ...query, search: appendToken(query.search, token) })}
					onHost={openHost}
				/>
			{:else if view === 'gallery'}
				<AssetGallery
					{items}
					{loading}
					selectedId={drawerOpen ? (selected?.id ?? null) : null}
					onOpen={open}
				/>
			{:else}
				<ListHeader
					sticky
					top={barH}
					follow={scrollRef}
					lead={WEB_ASSET_LEAD_COLUMNS}
					columns={shownColumns}
					{selectAllChecked}
					selectAllLabel="Select all web assets on this page"
					onSelectAll={toggleSelectAll}
					sortKey={sort.key}
					sortDir={sort.dir}
					onSort={toggleSort}
				/>
				<ScrollArea orientation="horizontal" bind:ref={scrollRef}>
					<div
						class="divide-y divide-border/50 transition-opacity {loading ? 'opacity-60' : ''}"
						{@attach rows.track}
					>
						{#each items as s, i (s.id)}
							<AssetRow
								sub={s}
								index={i}
								{apex}
								columns={shownColumns}
								checked={selection.has(s.id)}
								onCheck={toggleCheck}
								selected={drawerOpen && selected?.id === s.id}
								focused={rows.index === i}
								pad={rowPad}
								onOpen={open}
								onHost={openHost}
								onFilter={applyDsl}
								onEvidence={openEvidence}
								{hostsWithTitle}
								{hostsWithRender}
								loadServices={(host) => servicesOn(projectId, scanId, 'host', host)}
								onServices={onTab ? showServices : undefined}
								onVulns={onTab ? showVulns : undefined}
								onStructure={(sub) => {
									structureScanId = sub.scan_id;
									structureHost = sub.name;
								}}
								recheck={rechecks.latest(scanId, s.name)}
								onRescan={may(Feature.SCANS)
									? (sub) => rescan(selectionOf([pickOf(sub)]))
									: undefined}
								onRescanOptions={may(Feature.SCANS)
									? (sub) => (rescanOptionsFor = selectionOf([pickOf(sub)]))
									: undefined}
							/>
						{/each}
					</div>
				</ScrollArea>
			{/if}

			{#if !errored && total > 0 && !groupBy}
				<ResultsPagination
					{total}
					capped={totalCapped}
					page={pageIndex}
					{pageSize}
					noun={WEB.noun}
					plural={WEB.nounPlural}
					onPage={(p) => (pageIndex = p)}
					onPageSize={(s) => {
						pageSize = s;
						pageIndex = 0;
					}}
				/>
			{/if}
		</div>
		{#if insightsOpen}
			<CheckRail
				label="Web hygiene"
				summary={hygiene}
				breakdown={hygieneRail}
				evaluatedLabel="checked"
				pendingLabel="pending evaluation"
				noneKey={HYGIENE_NONE}
				toneDot={TONE_DOT}
				toneLabel={TONE_LABEL}
				selected={query.hygiene}
				top={barH}
				onToggle={toggleHygiene}
				onClose={() => (insightsOpen = false)}
			/>
		{/if}
		{#if postureOpen}
			<CheckRail
				label="Domain posture"
				summary={posture}
				breakdown={postureRail}
				evaluatedLabel="under a checked zone"
				pendingLabel="under a zone not checked"
				emptyText="Not scanned"
				noneKey={POSTURE_NONE}
				toneDot={TONE_DOT}
				toneLabel={TONE_LABEL}
				selected={query.posture}
				top={barH}
				onToggle={togglePosture}
				onClose={() => (postureOpen = false)}
			/>
		{/if}
	</div>
</Card.Root>

<RowSelectionBar
	count={pickedCount}
	dimension={SurfaceDimension.WEB_ASSETS}
	{projectId}
	{scanId}
	copy={[
		{ label: 'names', values: () => selection.rows().map((s) => s.name) },
		{
			label: 'URLs',
			values: () =>
				selection
					.rows()
					.map((s) => s.http_url ?? '')
					.filter(Boolean)
		}
	]}
	hide={hideOptions}
	onHide={(tokens) => {
		setQuery({ ...query, search: appendTokens(query.search, tokens) });
		selection.clear();
	}}
	ids={() => selection.ids()}
	{exportFilters}
	onDeleted={() => {
		selection.clear();
		void refresh();
	}}
	onClear={() => selection.clear()}
>
	{#snippet actions()}
		{#if proxies.length && may(Feature.BURP)}
			<ProxySend
				connectors={proxies}
				catalog={proxyCatalog}
				count={Math.min(pickedCount, MAX_HANDOFF)}
				variant="ghost"
				onSend={sendSelection}
			/>
		{/if}
		{#if may(Feature.SCANS)}
			<RescanAction
				count={pickedCount}
				dimension={SurfaceDimension.WEB_ASSETS}
				busy={rescanBusy}
				onRescan={rescanSelection}
			/>
			<Button variant="ghost" size="sm" onclick={openRescanOptions}>
				<Settings2 class="h-3.5 w-3.5 text-muted-foreground" />
				Options
			</Button>
		{/if}
	{/snippet}
</RowSelectionBar>

<WebAssetDetailSheet
	sub={selected}
	open={drawerOpen}
	focus={sheetFocus}
	onOpenChange={(o) => (drawerOpen = o)}
	{projectId}
	scanId={selected?.scan_id || scanId}
	scopeScanId={scanId}
	index={selectedIndex}
	pageOffset={pageIndex * pageSize}
	{total}
	capped={totalCapped}
	onStep={step}
	onCloseAutoFocus={rows.restore}
	onFilter={applyDsl}
	onPivot={openHost}
	onOpenEndpoints={onTab ? (h) => onTab(EP.tab, exactToken('host', h)) : undefined}
/>

<ShortcutsDialog bind:open={shortcutsOpen} shortcuts={SHORTCUTS} />

<HostStructureDialog
	host={structureHost}
	open={structureHost !== null}
	onOpenChange={(o) => {
		if (!o) structureHost = null;
	}}
	{projectId}
	scanId={structureScanId || scanId}
	onOpenEndpoints={onTab ? (h) => onTab(EP.tab, exactToken('host', h)) : undefined}
/>

<LaunchDialog
	open={rescanOptionsFor !== null}
	rescan={rescanOptionsFor
		? {
				selection: rescanOptionsFor,
				dimension: SurfaceDimension.WEB_ASSETS,
				targetType,
				seedKind: seedKindFor(rechecks.schema, SurfaceDimension.WEB_ASSETS),
				assets: rescanOptionsFor.picks?.map((pick) => pick.value) ?? [],
				queryLabel: rescanOptionsFor.query ? queryLabel() : undefined
			}
		: null}
	onClose={() => {
		rescanOptionsFor = null;
		selection.clear();
	}}
/>
