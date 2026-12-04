<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { RowCursor } from './table/row-cursor.svelte';
	import ShortcutsDialog, { type Shortcut } from '$lib/components/shortcuts-dialog.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { page as appPage } from '$app/state';
	import { onDestroy, untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { SvelteURLSearchParams } from 'svelte/reactivity';
	import X from '@lucide/svelte/icons/x';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import SearchX from '@lucide/svelte/icons/search-x';
	import Waypoints from '@lucide/svelte/icons/waypoints';
	import History from '@lucide/svelte/icons/history';

	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import EmptyState from '$lib/components/empty-state.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';

	import QueryBar from './query-bar/query-bar.svelte';
	import {
		inPopover,
		onControl,
		asDensity,
		DEFAULT_DENSITY,
		type Density,
		readPref,
		rowPadding,
		selectAllState,
		writePref,
		fitColumns,
		trackWidth
	} from './table/columns';
	import { keyTaken, topLayer } from '$lib/utilities/layers';
	import ListHeader from './table/list-header.svelte';
	import ResultsPagination from './table/results-pagination.svelte';
	import GroupList from './table/group-list.svelte';
	import SelectionBar from './table/selection-bar.svelte';
	import RowSelectionBar from './table/row-selection-bar.svelte';
	import { RowSelection } from './table/selection.svelte';
	import FilterToolbar from './table/filter-toolbar.svelte';
	import ViewControls from './table/view-controls.svelte';
	import type { FacetSpec, SignalSpec } from './table/filter-toolbar';
	import { holdsNew, newSignal, overlaps, withNew } from './table/suggestions';
	import { createSuggestions } from './table/suggestions.svelte';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import Layers from '@lucide/svelte/icons/layers';
	import Network from '@lucide/svelte/icons/network';
	import Rows3 from '@lucide/svelte/icons/rows-3';
	import ChevronsDownUp from '@lucide/svelte/icons/chevrons-down-up';
	import EndpointRow from './endpoints/endpoint-row.svelte';
	import Outline from './endpoints/outline.svelte';
	import HostTable from './endpoints/host-table.svelte';
	import HostCrumbs from './endpoints/host-crumbs.svelte';
	import HostHeader from './endpoints/host-header.svelte';
	import CoverageStrip from './endpoints/coverage-strip.svelte';
	import EndpointDetailSheet from './endpoint-detail-sheet.svelte';
	import { collectRows, copyBranch, copyWordlist, hostNode } from './endpoints/branch-actions';
	import { handoffToProxy } from './endpoints/proxy';
	import ProxySend from './endpoints/proxy-send.svelte';
	import { MAX_HANDOFF, type ActionKind } from '$lib/config/connectors';
	import type { HandoffRequest } from '$lib/types/connector';
	import {
		ENDPOINT_COLUMNS,
		ENDPOINT_LEAD_COLUMNS,
		DEFAULT_VISIBLE_ENDPOINT_COLUMNS,
		DEFAULT_VISIBLE_OUTLINE_COLUMNS,
		HOST_COLUMNS,
		HOST_LEAD_COLUMNS,
		OUTLINE_HIDDEN_COLUMNS,
		OUTLINE_LEAD_COLUMNS
	} from './endpoints/columns';

	import { endpointsApi } from '$lib/api/scan-results';
	import { rechecks } from '$lib/stores/rechecks.svelte';
	import { seedKindFor, selectionLabel, startRescan } from '$lib/utilities/rechecks';
	import type { SeedSelection } from '$lib/types/recheck';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import { endpointQuerySchema } from '$lib/stores/query-schema.svelte';
	import { connectors as connectorStore } from '$lib/stores/connectors.svelte';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import { SURFACE, SurfaceDimension, type ResultTab } from '$lib/config/surface';
	import { EndpointSource, STATIC_CLASSES } from '$lib/config/endpoints';
	import Hint from '$lib/components/hint.svelte';
	import type { IconComponent } from '$lib/config/icons';
	import {
		hideLabel,
		excludeToken,
		appendTokens,
		appendToken,
		exactToken,
		type Facet
	} from '$lib/utilities/scan-insights';
	import {
		compileEndpointQuery,
		emptyEndpointQuery,
		endpointActiveFacetCount,
		endpointQueryChips,
		highlightTerms,
		hostOnlyToken,
		EMPTY_ENDPOINT_FACETS,
		ENDPOINT_CLASS_TABS,
		ENDPOINT_SORTS,
		ENDPOINT_VIEWS,
		HOST_SORTS,
		type EndpointCoverageRead,
		type EndpointFacetSet,
		type EndpointFilter,
		type EndpointQuery,
		type EndpointRead as Endpoint,
		type EndpointSummary,
		type EndpointTree,
		type EndpointFacet,
		type EndpointView,
		type FolderChip,
		type HostBrief,
		type HostPage,
		type GonePage,
		type TreeNode
	} from '$lib/utilities/endpoints';
	import type { Crumb } from './endpoints/outline-context';
	import type { QueryError, QueryGroups, QueryLeads } from '$lib/types/asset-query';
	import { RESULTS_PAGE_SIZE, SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { afterPause } from '$lib/utilities/debounce';
	import { UrlSync, onPopSearch } from '$lib/utilities/url-history.svelte';
	import { LiveRefresh, Throttled } from '$lib/utilities/live-results';
	import { TabCounts } from '$lib/utilities/tab-counts.svelte';
	import { formatShortDate } from '$lib/utilities/dates';
	import { quoted } from '$lib/utilities/query-lexer';

	interface Props {
		scanId: string;
		projectWide?: boolean;
		projectId: string;
		targetType?: string;
		active?: boolean;
		revision?: number;
		onTab?: (tab: ResultTab, filter?: string) => void;
		onScanTotal?: (total: number) => void;
		query?: EndpointQuery;
	}

	let {
		scanId,
		projectWide = false,
		projectId,
		targetType = '',
		active = true,
		revision = 0,
		onTab,
		onScanTotal,
		query = $bindable({
			...emptyEndpointQuery(),
			search: appPage.url.searchParams.get('ep_q') ?? '',
			host: appPage.url.searchParams.get('ep_host') ?? '',
			dir: appPage.url.searchParams.get('ep_dir') ?? ''
		})
	}: Props = $props();

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const VULN = SURFACE[SurfaceDimension.VULNERABILITIES];

	const EP = SURFACE[SurfaceDimension.ENDPOINTS];

	let ready = $derived(Boolean(projectId) && (projectWide || Boolean(scanId)));

	const DEFAULT_SORT = { key: 'relevance', dir: -1 as const };
	const DEFAULT_HIDE_STATIC: Record<string, boolean> = { hosts: true, merged: true, list: false };

	function normalizeView(raw: string | null | undefined): EndpointView {
		return raw && (ENDPOINT_VIEWS as readonly string[]).includes(raw)
			? (raw as EndpointView)
			: 'hosts';
	}

	const initial = appPage.url.searchParams;
	const initialSort = initial.get('ep_sort')?.split(':') ?? [];

	let listColumnsPref = $state<string[] | null>(readPref(STORAGE_KEYS.endpointsColumns, null));
	let outlineColumnsPref = $state<string[] | null>(
		readPref(STORAGE_KEYS.endpointsOutlineColumns, null)
	);
	let hostColumnsPref = $state<string[] | null>(readPref(STORAGE_KEYS.endpointsHostColumns, null));
	let density = $state<Density>(
		asDensity(readPref(STORAGE_KEYS.endpointsDensity, DEFAULT_DENSITY))
	);
	let pageSize = $state<number>(readPref(STORAGE_KEYS.endpointsPageSize, RESULTS_PAGE_SIZE));
	let view = $state<EndpointView>(
		normalizeView(initial.get('ep_view') ?? readPref(STORAGE_KEYS.endpointsView, 'hosts'))
	);
	let hideStaticPref = $state<Record<string, boolean>>(
		readPref(STORAGE_KEYS.endpointsHideStatic, DEFAULT_HIDE_STATIC)
	);
	let hideRootOnly = $state<boolean>(readPref(STORAGE_KEYS.endpointsHideRootOnly, true));
	let sort = $state<{ key: string; dir: 1 | -1 }>(
		initialSort[0]
			? { key: initialSort[0], dir: initialSort[1] === 'desc' ? -1 : 1 }
			: { ...DEFAULT_SORT }
	);
	let hostSort = $state<{ key: string; dir: 1 | -1 }>({ ...DEFAULT_SORT });
	let pageIndex = $state(Math.max(0, Number(initial.get('ep_page') ?? 1) - 1));

	let items = $state<Endpoint[]>([]);
	let total = $state(0);
	let totalCapped = $state(false);
	let queryError = $state<QueryError | null>(null);
	let queryReady = $state(true);
	let loading = $state(true);
	let refreshing = $state(false);
	let errored = $state(false);
	let loadError = $state<string | null>(null);
	let facets = $state<EndpointFacetSet>(EMPTY_ENDPOINT_FACETS);
	let facetsLoaded = $state(false);
	let accountLoaded = $state(false);
	let leadSet = $state<QueryLeads | null>(null);
	let groupBy = $state<string>(initial.get('ep_group') ?? '');
	let groupSet = $state<QueryGroups | null>(null);
	let groupFailed = $state(false);
	let groupLoading = $state(false);
	let groupReq = 0;
	let facetsReq = 0;
	let accountReq = 0;
	let tree = $state<EndpointTree | null>(null);
	let treeLoading = $state(false);
	let treeFailed = $state(false);
	let treeReq = 0;
	let hosts = $state<HostPage | null>(null);
	let hostPage = $state(1);
	let hostsLoading = $state(false);
	let hostsFailed = $state(false);
	let hostsReq = 0;
	const hostCursor = new RowCursor('data-host-row-index');
	let pendingHost: 'first' | 'last' | null = null;
	let brief = $state<HostBrief | null>(null);
	let briefLoading = $state(false);
	let briefReq = 0;
	let openKeys = $state<string[]>([]);
	let outline = $state<ReturnType<typeof Outline> | null>(null);
	let expandedCount = $state(0);
	let goneLens = $state(false);
	let gonePage = $state<GonePage | null>(null);
	let goneLoading = $state(false);
	let goneFailed = $state(false);
	let goneIndex = $state(0);
	let goneReq = 0;
	let headEl = $state<HTMLElement | null>(null);
	let crumbs = $state<Crumb[]>([]);
	let coverage = $state<EndpointCoverageRead[]>([]);
	let summary = $state<EndpointSummary | null>(null);

	let selected = $state<Endpoint | null>(null);
	let drawerOpen = $state(false);
	const rowCursor = new RowCursor('data-endpoint-row-index');
	let shortcutsOpen = $state(false);
	let queryBar = $state<ReturnType<typeof QueryBar> | null>(null);
	let pendingSelect: 'first' | 'last' | null = null;

	let seen = $state(false);
	$effect(() => {
		if (active) seen = true;
	});

	let isList = $derived(view === 'list');
	let isMerged = $derived(view === 'merged');
	let inHost = $derived(view === 'hosts' && !!query.host);
	let atEstate = $derived(view === 'hosts' && !query.host);
	let isTree = $derived(inHost || isMerged);
	let hideStatic = $derived(hideStaticPref[view] ?? DEFAULT_HIDE_STATIC[view] ?? false);
	let scanTotal = $derived(facets.total);
	let staticTotal = $derived(facets.static_total);
	let pageCount = $derived(Math.max(1, Math.ceil(total / pageSize)));
	let selectedIndex = $derived(selected ? items.findIndex((e) => e.id === selected?.id) : -1);
	let columnOptions = $derived(
		atEstate
			? HOST_COLUMNS
			: isTree
				? ENDPOINT_COLUMNS.filter((c) => !OUTLINE_HIDDEN_COLUMNS.has(c.key))
				: ENDPOINT_COLUMNS
	);
	let visible = $derived(
		atEstate
			? (hostColumnsPref ?? HOST_COLUMNS.map((c) => c.key))
			: isTree
				? (outlineColumnsPref ?? DEFAULT_VISIBLE_OUTLINE_COLUMNS)
				: (listColumnsPref ?? DEFAULT_VISIBLE_ENDPOINT_COLUMNS)
	);
	let chosenColumns = $derived(columnOptions.filter((c) => visible.includes(c.key)));
	let tableWidth = $state(0);
	let shownColumns = $derived(
		fitColumns(
			chosenColumns,
			tableWidth,
			atEstate ? HOST_LEAD_COLUMNS : isTree ? OUTLINE_LEAD_COLUMNS : ENDPOINT_LEAD_COLUMNS,
			!atEstate && !isTree
		)
	);
	let foldedColumns = $derived(
		chosenColumns.filter((c) => !shownColumns.includes(c)).map((c) => c.key)
	);
	let filtered = $derived(endpointActiveFacetCount({ ...query, host: '' }) > 0 || !!query.search);
	let chips = $derived(endpointQueryChips(query).filter((c) => !(inHost && c.id === 'host')));
	const LENSES: { value: EndpointView; label: string; icon: IconComponent }[] = [
		{ value: 'hosts', label: 'Web assets', icon: Network },
		{ value: 'merged', label: 'Across web assets', icon: Layers },
		{ value: 'list', label: 'List', icon: Rows3 }
	];
	let hasProxy = $derived(facets.source.some((f) => f.value === EndpointSource.PROXY));
	const oneFacet = (
		key: 'source' | 'interest' | 'statusClass',
		label: string,
		list: EndpointFacet[]
	): FacetSpec => ({
		key,
		label,
		options: list,
		selected: query[key] ? [query[key]] : [],
		onChange: (next) => setQuery({ ...query, [key]: next.at(-1) ?? '' }),
		loading: !facetsLoaded,
		single: true
	});
	let toolbarFacets = $derived.by((): FacetSpec[] =>
		[
			facets.source.length > 1 || query.source
				? oneFacet('source', 'Found by', facets.source)
				: null,
			oneFacet('interest', 'Interest', facets.interest),
			facets.status_class.length > 1 || query.statusClass
				? oneFacet('statusClass', 'Status', facets.status_class)
				: null
		].filter(
			(f): f is FacetSpec =>
				f !== null && (f.loading || f.options.length > 0 || f.selected.length > 0)
		)
	);
	let toolbarSignals = $derived.by((): SignalSpec[] => {
		const signals: SignalSpec[] = [
			newSignal(
				query.search,
				(search) => setQuery({ ...query, search, newOnly: false }),
				query.newOnly
			),
			{
				key: 'unverified',
				label: 'Not verified',
				on: query.probed === 'no',
				onToggle: () => setQuery({ ...query, probed: query.probed === 'no' ? 'any' : 'no' })
			}
		];
		if (hasProxy || query.browsed !== 'any') {
			signals.push(
				{
					key: 'browsed',
					label: 'Browsed',
					on: query.browsed === 'yes',
					onToggle: () => setQuery({ ...query, browsed: query.browsed === 'yes' ? 'any' : 'yes' })
				},
				{
					key: 'unbrowsed',
					label: 'Not browsed',
					on: query.browsed === 'no',
					onToggle: () => setQuery({ ...query, browsed: query.browsed === 'no' ? 'any' : 'no' })
				}
			);
		}
		signals.push({
			key: 'static',
			label: 'Hide static',
			on: hideStatic,
			onToggle: () => setHideStatic(!hideStatic),
			quiet: true
		});
		if (atEstate)
			signals.push({
				key: 'rootonly',
				label: 'Hide root-only web assets',
				on: hideRootOnly,
				onToggle: () => (hideRootOnly = !hideRootOnly),
				quiet: true
			});
		const gone = projectWide ? 0 : (summary?.gone ?? 0);
		if (gone > 0)
			signals.push({
				key: 'gone',
				label: 'Gone since the previous scan',
				on: goneLens,
				count: goneCount,
				onToggle: () => (goneLens = !goneLens)
			});
		return signals;
	});
	const leadSuggestions = createSuggestions({
		leads: () => leadSet?.leads ?? [],
		search: () => query.search,
		onSearch: (search) => setQuery({ ...query, search }),
		overlapping: () =>
			overlaps([
				[/\bsource:/, Boolean(query.source) || query.browsed !== 'any'],
				[/\binterest:/, Boolean(query.interest)],
				[/\bstatus:/, Boolean(query.statusClass)],
				[/\bis:probed\b|\bis:verified\b/, query.probed !== 'any'],
				[/\bhost:/, Boolean(query.host)],
				[/\bdir:|\bpath:/, Boolean(query.dir)],
				[/\bclass:/, Boolean(query.endpointClass)],
				[/\bis:new\b|\bseen:/, query.newOnly || holdsNew(query.search)]
			]),
		total: () => total,
		leadTotal: () => leadSet?.total ?? null,
		countable: () => !goneLens,
		ready: () => ready,
		scope: () => `${projectId}:${scanId}:${leadSig}`,
		count: (queries) => endpointsApi.counts(projectId, scanId, queries, leadFilter)
	});
	let toolbarExtras = $derived([
		...leadSuggestions.applied,
		...(query.host && !inHost
			? [
					{
						id: 'host',
						label: query.host,
						mono: true,
						onRemove: () => setQuery({ ...query, host: '' })
					}
				]
			: []),
		...(query.dir
			? [
					{
						id: 'dir',
						label: query.dir,
						mono: true,
						onRemove: () => setQuery({ ...query, dir: '', subtree: true })
					}
				]
			: []),
		...(query.probed === 'yes'
			? [{ id: 'probed', label: 'Verified', onRemove: () => setQuery({ ...query, probed: 'any' }) }]
			: [])
	]);
	function clearFilters() {
		setQuery({
			...emptyEndpointQuery(),
			search: withNew(leadSuggestions.cleared(), false),
			host: inHost ? query.host : '',
			endpointClass: query.endpointClass
		});
		goneLens = false;
	}
	let rowPad = $derived(rowPadding(density));
	let known = $derived((name: string) => endpointQuerySchema.byName.has(name));
	let terms = $derived(highlightTerms(query.search, known));
	let classTab = $derived(query.endpointClass || 'all');
	let classTabs = $derived(
		hideStatic ? ENDPOINT_CLASS_TABS.filter((t) => !STATIC_CLASSES.has(t.key)) : ENDPOINT_CLASS_TABS
	);
	const tabCounts = new TabCounts();
	let tabQuery = $derived({ ...query, endpointClass: '' });
	let tabFiltered = $derived(
		endpointActiveFacetCount({ ...tabQuery, host: '' }) > 0 || !!tabQuery.search.trim()
	);
	let classCounts = $derived.by(() => {
		if (tabFiltered) return tabCounts.counts;
		if (inHost) {
			if (!brief || brief.host !== query.host) return null;
			const all = Object.values(brief.by_class).reduce((a, b) => a + b, 0);
			const m: Record<string, number> = { all: hideStatic ? all - brief.static_total : all };
			for (const [k, v] of Object.entries(brief.by_class)) m[k] = v;
			return m;
		}
		if (!facetsLoaded) return null;
		const m: Record<string, number> = { all: hideStatic ? scanTotal - staticTotal : scanTotal };
		for (const f of facets.endpoint_class) m[f.value] = f.count;
		return m;
	});
	let proxies = $derived(connectorStore.items);
	let catalog = $derived(connectorStore.catalog);

	$effect(() => {
		if (listColumnsPref) writePref(STORAGE_KEYS.endpointsColumns, listColumnsPref);
	});
	$effect(() => {
		if (outlineColumnsPref) writePref(STORAGE_KEYS.endpointsOutlineColumns, outlineColumnsPref);
	});
	$effect(() => {
		if (hostColumnsPref) writePref(STORAGE_KEYS.endpointsHostColumns, hostColumnsPref);
	});
	$effect(() => writePref(STORAGE_KEYS.endpointsDensity, density));
	$effect(() => writePref(STORAGE_KEYS.endpointsPageSize, pageSize));
	$effect(() => writePref(STORAGE_KEYS.endpointsView, view));
	$effect(() => writePref(STORAGE_KEYS.endpointsHideStatic, hideStaticPref));
	$effect(() => writePref(STORAGE_KEYS.endpointsHideRootOnly, hideRootOnly));

	$effect(() => {
		const id = projectId;
		if (!seen || !id) return;
		untrack(() => {
			void connectorStore.load(id);
			void connectorStore.loadCatalog();
		});
	});

	$effect(() => {
		const search = query.search;
		if (view !== 'hosts' || !search.trim()) return;
		untrack(() => {
			if (query.host) return;
			const host = hostOnlyToken(search, known);
			if (host) enterHost(host);
		});
	});

	function compiled(
		q: EndpointQuery,
		sortKey: string,
		dir: 1 | -1,
		pageNo: number,
		size: number
	): EndpointFilter {
		return { ...compileEndpointQuery(q, sortKey, dir, pageNo, size), hide_static: hideStatic };
	}

	let rescanBusy = $state(false);
	let rescanOptionsFor = $state<SeedSelection | null>(null);

	$effect(() => {
		if (!active || !projectId) return;
		void rechecks.loadSchema();
	});

	function queryLabel(): string {
		return selectionLabel(
			query.search,
			chips.map((c) => c.label)
		);
	}

	function querySelection(): SeedSelection {
		const {
			page: _p,
			size: _z,
			sort: _s,
			direction: _d,
			...filter
		} = compiled(query, 'path', 1, 1, 1);
		return {
			dimension: SurfaceDimension.ENDPOINTS,
			query: { filter, scan_ids: scanId ? [scanId] : [] }
		};
	}

	async function rescanAllMatching() {
		if (rescanBusy) return;
		rescanBusy = true;
		await startRescan(projectId, querySelection());
		rescanBusy = false;
	}

	function openRescanAllOptions() {
		rescanOptionsFor = querySelection();
	}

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
		const filter = compiled(query, sort.key, sort.dir, pageIndex + 1, pageSize);
		const sig = JSON.stringify({ ...filter, page: 1 });
		if (sig !== lastSig && pageIndex !== 0 && !pendingSelect) {
			lastSig = sig;
			pageIndex = 0;
			return;
		}
		lastSig = sig;
		const my = ++reqId;
		loading = true;
		try {
			const res = await endpointsApi.search(projectId, scanId, filter);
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

	let treeFilter = $derived(compiled(query, sort.key, sort.dir, 1, 1));
	let treeSig = $derived(JSON.stringify(treeFilter) + (isMerged ? '|m' : '|h'));
	let loadedTreeSig = '';

	async function loadTree() {
		if (!ready || !isTree) return;
		const my = ++treeReq;
		loadedTreeSig = treeSig;
		treeLoading = true;
		try {
			const res = await endpointsApi.tree(
				projectId,
				scanId,
				isMerged ? 'merged' : 'host',
				treeFilter
			);
			if (my === treeReq) {
				tree = res;
				treeFailed = false;
			}
		} catch {
			if (my === treeReq) {
				tree = null;
				treeFailed = true;
				loadedTreeSig = '';
			}
		} finally {
			if (my === treeReq) treeLoading = false;
		}
	}

	let hostsFilter = $derived({
		...compiled({ ...query, host: '', dir: '' }, hostSort.key, hostSort.dir, 1, 1),
		hide_root_only: hideRootOnly,
		page: hostPage,
		size: RESULTS_PAGE_SIZE
	});
	let hostsSig = $derived(JSON.stringify(hostsFilter));
	let loadedHostsSig = '';

	async function loadHosts() {
		if (!ready || view !== 'hosts') return;
		const my = ++hostsReq;
		loadedHostsSig = hostsSig;
		hostsLoading = true;
		try {
			const res = await endpointsApi.treeHosts(projectId, scanId, hostsFilter);
			if (my !== hostsReq) return;
			hosts = res;
			hostsFailed = false;
			if (pendingHost) {
				const pick = pendingHost === 'first' ? res.items[0] : res.items.at(-1);
				pendingHost = null;
				if (pick) enterHost(pick.name);
			}
		} catch {
			if (my === hostsReq) {
				hosts = null;
				hostsFailed = true;
				loadedHostsSig = '';
			}
		} finally {
			if (my === hostsReq) hostsLoading = false;
		}
	}

	let briefSig = $derived(`${query.host}|${hideStatic}|${scanId}|${projectId}`);
	let loadedBriefSig = '';

	async function loadBrief() {
		if (!ready || !inHost) return;
		const my = ++briefReq;
		loadedBriefSig = briefSig;
		briefLoading = true;
		try {
			const res = await endpointsApi.hostBrief(projectId, scanId, query.host, hideStatic);
			if (my === briefReq) brief = res;
		} catch {
			if (my === briefReq) {
				brief = null;
				loadedBriefSig = '';
			}
		} finally {
			if (my === briefReq) briefLoading = false;
		}
	}

	$effect(() => {
		void treeSig;
		void hideRootOnly;
		untrack(() => (hostPage = 1));
	});

	let exportFilters = $derived(
		compiled(query, sort.key, sort.dir, 1, 1) as unknown as Record<string, unknown>
	);
	const selection = new RowSelection<Endpoint>();
	let checkedCount = $derived(selection.countOn(items));
	let selectAllChecked = $derived(selectAllState(checkedCount, items.length));

	function toggleCheck(e: Endpoint) {
		selection.toggle(e);
	}

	function toggleSelectAll() {
		selection.toggleAll(items);
	}

	async function selectBranch(node: TreeNode) {
		try {
			const { rows, capped } = await collectRows(
				{ projectId, scanId, filter: treeFilter, merged: isMerged },
				node
			);
			for (const row of rows) if (!selection.has(row.id)) selection.toggle(row);
			toast.success(
				capped
					? `First ${rows.length.toLocaleString()} endpoints selected`
					: `${rows.length.toLocaleString()} ${rows.length === 1 ? 'endpoint' : 'endpoints'} selected`
			);
		} catch {
			toast.error('Branch not selected');
		}
	}
	let leadFilter = $derived(compiled({ ...query, search: '' }, 'path', 1, 1, 1));
	let leadSig = $derived(JSON.stringify(leadFilter));
	let leadFilterWithQuery = $derived({ ...leadFilter, q: treeFilter.q });
	let groupSig = $derived(groupBy ? JSON.stringify(leadFilterWithQuery) + groupBy : '');
	let loadedLeadSig = '';

	async function loadLeads() {
		const sig = leadSig;
		loadedLeadSig = sig;
		try {
			const res = await endpointsApi.leads(projectId, scanId, leadFilter);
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
			const res = await endpointsApi.groups(projectId, scanId, groupBy, leadFilterWithQuery);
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

	async function loadFacets() {
		if (!ready) return;
		const my = ++facetsReq;
		try {
			const res = await endpointsApi.facets(projectId, scanId);
			if (my !== facetsReq) return;
			facets = res;
			onScanTotal?.(facets.total);
			facetsLoaded = true;
		} catch {
			if (my === facetsReq && !facetsLoaded) facets = EMPTY_ENDPOINT_FACETS;
		}
	}

	async function loadAccount() {
		if (!ready) return;
		const my = ++accountReq;
		try {
			const res = await endpointsApi.summary(projectId, scanId);
			if (my !== accountReq) return;
			summary = res;
			accountLoaded = true;
		} catch {
			if (my !== accountReq) return;
			summary = null;
		}
		if (projectWide) {
			coverage = [];
			return;
		}
		try {
			const res = await endpointsApi.coverage(projectId, scanId);
			if (my === accountReq) coverage = res;
		} catch {
			if (my === accountReq) coverage = [];
		}
	}

	const aggregates = () => {
		loadedTreeSig = '';
		loadedHostsSig = '';
		loadedBriefSig = '';
		return Promise.all([
			loadFacets(),
			loadGroups(),
			isTree ? loadTree() : Promise.resolve(),
			view === 'hosts' ? loadHosts() : Promise.resolve(),
			inHost ? loadBrief() : Promise.resolve(),
			loadAccount()
		]);
	};
	const liveAggregates = new Throttled(aggregates);

	async function refresh(quiet = false) {
		refreshing = !quiet;
		try {
			if (!quiet) loadedLeadSig = '';
			tabCounts.refresh();
			leadSuggestions.refresh();
			const heavy = quiet ? liveAggregates.call() : aggregates();
			await Promise.all([runSearch(), heavy ?? Promise.resolve()]);
		} finally {
			if (!quiet) refreshing = false;
		}
	}

	const liveRefresh = new LiveRefresh(() => refresh(true));
	$effect(() => {
		liveRefresh.notify(revision, active);
	});
	onDestroy(() => {
		liveRefresh.stop();
		liveAggregates.stop();
		tabCounts.clear();
	});

	$effect(() => {
		const filter = compiled(tabQuery, 'path', 1, 1, 1);
		const key = `${projectId}|${scanId}|${JSON.stringify(filter)}`;
		const filtered = tabFiltered;
		if (!ready || !seen || !queryReady) return;
		untrack(() => {
			if (filtered) tabCounts.track(key, () => endpointsApi.tabs(projectId, scanId, filter));
			else tabCounts.clear();
		});
	});

	$effect(() => {
		void JSON.stringify(query);
		void sort.key;
		void sort.dir;
		void pageIndex;
		void pageSize;
		void scanId;
		void projectId;
		void queryReady;
		void hideStatic;
		if (!seen || !ready) return;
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
		untrack(loadAccount);
	});

	$effect(() => {
		void treeSig;
		if (!seen || !isTree) return;
		if (treeSig === loadedTreeSig) return;
		return afterPause(loadTree);
	});

	$effect(() => {
		void hostsSig;
		if (!seen || view !== 'hosts') return;
		if (hostsSig === loadedHostsSig) return;
		return afterPause(loadHosts);
	});

	$effect(() => {
		void briefSig;
		if (!seen || !inHost) return;
		if (briefSig === loadedBriefSig) return;
		untrack(() => void loadBrief());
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

	function syncUrl() {
		try {
			const sp = new SvelteURLSearchParams(location.search);
			const set = (k: string, v: string | null) => (v ? sp.set(k, v) : sp.delete(k));
			set('ep_q', query.search || null);
			set('ep_host', query.host || null);
			set('ep_dir', query.dir || null);
			set('ep_group', groupBy || null);
			set('ep_view', view === 'hosts' ? null : view);
			set('ep_page', pageIndex > 0 ? String(pageIndex + 1) : null);
			set(
				'ep_sort',
				sort.key !== DEFAULT_SORT.key || sort.dir !== DEFAULT_SORT.dir
					? `${sort.key}:${sort.dir === 1 ? 'asc' : 'desc'}`
					: null
			);
			urlSync.write(sp);
		} catch {
			// ignore
		}
	}
	const urlSync = new UrlSync(['ep_q', 'ep_host', 'ep_dir', 'ep_group', 'ep_view']);

	function restoreUrl(sp: URLSearchParams) {
		const search = sp.get('ep_q') ?? '';
		const host = sp.get('ep_host') ?? '';
		const dir = sp.get('ep_dir') ?? '';
		if (search !== query.search || host !== query.host || dir !== query.dir) {
			query = { ...query, search, host, dir };
		}
		const group = sp.get('ep_group') ?? '';
		if (group !== groupBy) groupBy = group;
		const nextView = normalizeView(sp.get('ep_view'));
		if (nextView !== view) setView(nextView);
		const nextPage = Math.max(0, Number(sp.get('ep_page') ?? 1) - 1);
		if (nextPage !== pageIndex) pageIndex = nextPage;
		const [key, dir2] = sp.get('ep_sort')?.split(':') ?? [];
		const nextSort = key ? { key, dir: dir2 === 'desc' ? -1 : 1 } : DEFAULT_SORT;
		if (nextSort.key !== sort.key || nextSort.dir !== sort.dir)
			sort = { key: nextSort.key, dir: nextSort.dir as 1 | -1 };
	}
	$effect(() => onPopSearch(restoreUrl));
	$effect(() => {
		void query.search;
		void query.host;
		void query.dir;
		void groupBy;
		void pageIndex;
		void view;
		void sort.key;
		void sort.dir;
		if (!seen || !active) return;
		untrack(syncUrl);
	});

	function open(e: Endpoint) {
		selected = e;
		drawerOpen = true;
	}
	async function verifyBranch(node: TreeNode) {
		if (!node.host) return;
		const where = node.kind === 'host' ? node.host : `${node.path} on ${node.host}`;
		try {
			const res = await endpointsApi.verify(projectId, scanId, {
				host: node.host,
				dir_path: node.kind === 'host' ? null : node.path,
				limit: 500
			});
			if (!res.accepted) {
				toast.error(
					res.unverified
						? 'The worker did not accept the job.'
						: `Nothing under ${where} is unchecked.`
				);
				return;
			}
			toast.success(
				`Verification queued for ${res.queued.toLocaleString()} ${res.queued === 1 ? 'endpoint' : 'endpoints'} under ${where}`
			);
		} catch {
			toast.error('Verification not queued');
		}
	}
	function handoff(connectorId: string, body: HandoffRequest) {
		return handoffToProxy({
			connectorId,
			projectId,
			scanId,
			body,
			connectors: proxies,
			catalog
		});
	}
	function sendBranch(node: TreeNode, connectorId: string, kind: ActionKind) {
		const filter: EndpointFilter = {
			...treeFilter,
			host: isMerged ? (treeFilter.host ?? null) : node.host,
			dir_path: node.kind === 'host' ? null : node.path,
			subtree: true
		};
		return handoff(connectorId, { kind, filter, limit: MAX_HANDOFF });
	}
	function sendEndpoint(e: Endpoint, connectorId: string, kind: ActionKind) {
		return handoff(connectorId, { kind, endpoint_ids: [e.id] });
	}
	async function sendSelection(connectorId: string, kind: ActionKind) {
		const ids = selection.ids().slice(0, MAX_HANDOFF);
		if (await handoff(connectorId, { kind, endpoint_ids: ids })) selection.clear();
	}
	let branchScope = $derived({ projectId, scanId, filter: treeFilter, merged: isMerged });

	function reveal(e: Endpoint) {
		drawerOpen = false;
		goneLens = false;
		view = 'hosts';
		openKeys = [];
		setQuery({ ...query, host: e.host, dir: '', search: exactToken('path', e.path) });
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
		if (atEstate) {
			hostSort =
				hostSort.key === key ? { key, dir: hostSort.dir === 1 ? -1 : 1 } : { key, dir: -1 };
			return;
		}
		sort = sort.key === key ? { key, dir: sort.dir === 1 ? -1 : 1 } : { key, dir: 1 };
		pageIndex = 0;
	}
	function toggleCol(key: string) {
		const next = visible.includes(key) ? visible.filter((k) => k !== key) : [...visible, key];
		if (atEstate) hostColumnsPref = next;
		else if (isTree) outlineColumnsPref = next;
		else listColumnsPref = next;
	}
	let goneFilter = $derived(compiled(query, sort.key, sort.dir, goneIndex + 1, pageSize));
	let goneCount = $derived.by(() => {
		if (goneLens && gonePage && !goneLoading && !gonePage.total_capped) return gonePage.total;
		return filtered || hideStatic || query.host ? null : (summary?.gone ?? null);
	});
	let goneSig = $derived(JSON.stringify(goneFilter));
	let loadedGoneSig = '';

	async function loadGone() {
		if (!ready) return;
		const my = ++goneReq;
		loadedGoneSig = goneSig;
		goneLoading = true;
		try {
			const res = await endpointsApi.gone(projectId, scanId, goneFilter);
			if (my === goneReq) {
				gonePage = res;
				goneFailed = false;
			}
		} catch {
			if (my === goneReq) {
				gonePage = null;
				goneFailed = true;
				loadedGoneSig = '';
			}
		} finally {
			if (my === goneReq) goneLoading = false;
		}
	}

	$effect(() => {
		void goneSig;
		if (!seen || !goneLens) return;
		if (goneSig === loadedGoneSig) return;
		return afterPause(loadGone);
	});

	$effect(() => {
		void query;
		void sort.key;
		untrack(() => (goneIndex = 0));
	});

	function setHideStatic(value: boolean) {
		hideStaticPref = { ...hideStaticPref, [view]: value };
		pageIndex = 0;
	}
	let hideOptions = $derived([
		{
			label: hideLabel([...new Set(selection.rows().map((e) => e.path))], 'paths'),
			tokens: () => [...new Set(selection.rows().map((e) => excludeToken('path', e.path)))]
		},
		{
			label: hideLabel([...new Set(selection.rows().map((e) => e.host))], 'web assets'),
			tokens: () => [...new Set(selection.rows().map((e) => excludeToken('host', e.host)))]
		}
	]);

	function setQuery(q: EndpointQuery) {
		query = q;
		pageIndex = 0;
	}
	function setView(v: EndpointView) {
		view = v;
		if (v !== 'hosts') openKeys = [];
	}
	function setClassTab(key: string) {
		setQuery({ ...query, endpointClass: key === 'all' ? '' : key });
	}
	function drillGroup(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		groupBy = '';
	}
	function applyDsl(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		drawerOpen = false;
	}
	function showInList(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		view = 'list';
	}
	function pivotHost(host: string) {
		setQuery({ ...query, search: appendToken(query.search, exactToken('host', host)) });
	}
	function showHost(filter: string) {
		drawerOpen = false;
		syncUrl();
		onTab?.(WEB.tab, filter);
	}

	function enterHost(host: string, chip?: FolderChip) {
		openKeys = chip && chip.path !== '/' ? [`${host}${chip.path}`] : [];
		view = 'hosts';
		hostCursor.index = -1;
		setQuery({
			...query,
			host,
			dir: '',
			search: hostOnlyToken(query.search, known) ? '' : query.search
		});
	}
	function leaveHost() {
		openKeys = [];
		setQuery({ ...query, host: '', dir: '' });
	}
	function stepHost(dir: -1 | 1) {
		if (!hosts) return;
		const at = hosts.items.findIndex((n) => n.name === query.host);
		if (at < 0) return;
		const next = at + dir;
		if (next >= 0 && next < hosts.items.length) {
			enterHost(hosts.items[next].name);
			return;
		}
		const pages = Math.ceil(hosts.total / hosts.size);
		if (dir === 1 && hosts.page < pages) {
			pendingHost = 'first';
			hostPage = hosts.page + 1;
		} else if (dir === -1 && hosts.page > 1) {
			pendingHost = 'last';
			hostPage = hosts.page - 1;
		}
	}
	async function searchHosts(term: string): Promise<TreeNode[]> {
		const res = await endpointsApi.treeHosts(projectId, scanId, {
			...hostsFilter,
			q: [hostsFilter.q, `host:${quoted(term)}`].filter(Boolean).join(' and '),
			page: 1
		});
		return res.items;
	}
	function acrossHosts() {
		openKeys = [];
		setQuery({ ...query, host: '', dir: '' });
		view = 'merged';
	}
	let hostRoot = $derived(tree?.nodes[0] ?? null);
	let hostStandIn = $derived(hostRoot ?? hostNode(query.host));

	const SHORTCUTS: Shortcut[] = [
		['j / k', `Move between ${EP.nounPlural} or ${WEB.nounPlural}, also in the open sheet`],
		['Enter', `Open the ${EP.noun}, or list a ${WEB.noun}'s ${EP.nounPlural}`],
		['[ / ]', `Previous or next ${WEB.noun}`],
		['Backspace', `Back to all ${WEB.nounPlural}`],
		['/', 'Search'],
		['Esc', 'Clear the highlight']
	];

	$effect(() => {
		if (drawerOpen && isList) rowCursor.follow(selectedIndex);
	});

	function onKey(e: KeyboardEvent) {
		if (!active || e.metaKey || e.ctrlKey || e.altKey) return;
		if (keyTaken(e.target) || drawerOpen || topLayer() || inPopover(e.target)) return;
		if (e.key === '?') {
			e.preventDefault();
			shortcutsOpen = true;
			return;
		}
		if (inHost) {
			if (e.key === '[') {
				e.preventDefault();
				stepHost(-1);
			} else if (e.key === ']') {
				e.preventDefault();
				stepHost(1);
			} else if (e.key === 'Backspace') {
				e.preventDefault();
				leaveHost();
			}
			return;
		}
		if (atEstate) {
			const rows = hosts?.items ?? [];
			if (!rows.length) return;
			const drill = e.key === 'Enter' || e.key === 'ArrowRight';
			if (drill && onControl(e.target, '[data-host-row]')) return;
			if (drill && hostCursor.index >= 0 && rows[hostCursor.index]) {
				e.preventDefault();
				enterHost(rows[hostCursor.index].name);
				return;
			}
			hostCursor.keys(e, rows.length, () => {});
			return;
		}
		if (!isList || !items.length) return;
		if (e.key === 'Enter' && onControl(e.target, '[data-endpoint-row-index] > [role=button]'))
			return;
		rowCursor.keys(e, items.length, (i) => open(items[i]));
	}

	let barH = $state(0);
	let scrollRef = $state<HTMLElement | null>(null);
</script>

<svelte:window onkeydown={onKey} />

<div
	class="relative z-20 bg-background md:sticky md:top-[var(--scan-tabs-h,0px)] md:pt-2"
	bind:this={headEl}
	bind:clientHeight={barH}
>
	<QueryBar
		bind:this={queryBar}
		{active}
		store={endpointQuerySchema}
		recentsKey={SURFACE[SurfaceDimension.ENDPOINTS].recentsKey}
		hint={inHost ? 'path:/api or is:param' : 'is:param and is:live'}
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
	/>
	{#if isTree && !goneLens && crumbs.length}
		<div
			class="absolute inset-x-0 top-full flex h-8 items-center gap-1 overflow-hidden border-x border-b bg-card/95 px-4 text-xs shadow-sm backdrop-blur"
		>
			{#each crumbs as crumb, i (crumb.key)}
				{#if i > 0}<span class="text-muted-foreground/60" aria-hidden="true">›</span>{/if}
				<button
					type="button"
					class="max-w-64 truncate font-mono text-muted-foreground hover:text-foreground"
					onclick={() => outline?.jumpTo(crumb.key)}
				>
					{crumb.name}
				</button>
			{/each}
		</div>
	{/if}
</div>

{#snippet emptyStates()}
	{#if queryError}
		<EmptyState
			icon={SearchX}
			title="Query did not run"
			description={queryError.message}
			class="rounded-none border-0 bg-transparent py-16"
		/>
	{:else if filtered || (hideStatic && scanTotal > 0)}
		<EmptyState
			icon={SearchX}
			title={atEstate ? 'No web assets match' : 'No endpoints match'}
			description={hideStatic && !filtered ? 'All matching endpoints are static files.' : undefined}
			class="rounded-none border-0 bg-transparent py-16"
		>
			{#if filtered}
				<Button
					size="sm"
					variant="outline"
					onclick={() => setQuery({ ...emptyEndpointQuery(), host: query.host })}
				>
					<X class="h-4 w-4" /> Clear filters
				</Button>
			{:else}
				<Button size="sm" variant="outline" onclick={() => setHideStatic(false)}>
					Show static files
				</Button>
			{/if}
		</EmptyState>
	{:else if atEstate && hideRootOnly && (hosts?.root_only ?? 0) > 0}
		<EmptyState
			icon={Waypoints}
			title="Root pages only"
			description="Every web asset has only its root page."
			class="rounded-none border-0 bg-transparent py-16"
		>
			<Button size="sm" variant="outline" onclick={() => (hideRootOnly = false)}>
				Show root-only web assets
			</Button>
		</EmptyState>
	{:else}
		<EmptyState
			icon={Waypoints}
			title={projectWide ? 'No endpoints' : 'No endpoints in this scan'}
			class="rounded-none border-0 bg-transparent py-16"
		/>
	{/if}
{/snippet}

{#snippet retryState()}
	<EmptyState
		icon={TriangleAlert}
		title="Endpoints not loaded"
		description={loadError ?? undefined}
		class="rounded-none border-0 bg-transparent py-16"
	>
		<Button size="sm" variant="outline" onclick={() => refresh()}>Retry</Button>
	</EmptyState>
{/snippet}

<Card.Root
	class="gap-0 overflow-clip rounded-t-none border-t-0 py-0"
	{@attach trackWidth((w) => (tableWidth = w))}
	{@attach hostCursor.track}
>
	<div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b pt-2 pr-3 pl-2 sm:pt-0">
		<div class="order-last min-w-0 grow basis-full sm:order-none sm:basis-0">
			<CountTabs
				tabs={classTabs}
				value={classTab}
				counts={classCounts}
				capped={tabFiltered ? tabCounts.capped : null}
				onChange={setClassTab}
			/>
		</div>
		{#if view !== 'list' && expandedCount > 0}
			<Hint text="Collapse all folders">
				{#snippet child(props)}
					<Button
						{...props}
						variant="outline"
						size="icon-sm"
						class="h-7 w-7 shrink-0"
						aria-label="Collapse all"
						onclick={() => outline?.collapseAll()}
					>
						<ChevronsDownUp class="size-3.5" />
					</Button>
				{/snippet}
			</Hint>
		{/if}
		<ToggleGroup.Root
			type="single"
			variant="outline"
			size="sm"
			class="shrink-0"
			value={view}
			onValueChange={(v) => v && setView(v as EndpointView)}
			aria-label="View"
		>
			{#each LENSES as lens (lens.value)}
				<Hint text={lens.label}>
					{#snippet child(props)}
						<ToggleGroup.Item
							{...props}
							value={lens.value}
							class="h-7 gap-1.5 px-2 text-xs font-normal"
							aria-label={lens.label}
						>
							<lens.icon class="size-3.5" />
							<span class="hidden xl:inline">{lens.label}</span>
						</ToggleGroup.Item>
					{/snippet}
				</Hint>
			{/each}
		</ToggleGroup.Root>
	</div>

	<SelectionBar
		noun={EP.noun}
		nounPlural={EP.nounPlural}
		{total}
		{totalCapped}
		maxAssets={rechecks.schema?.max_assets ?? 0}
		queryActive={Boolean(query.search.trim()) || chips.length > 0 || Boolean(query.host)}
		query={queryLabel()}
		busy={rescanBusy}
		onRescanAll={rescanAllMatching}
		onRescanAllOptions={openRescanAllOptions}
	/>

	{#if inHost}
		<HostCrumbs
			host={query.host}
			ranked={hosts?.items ?? []}
			offset={hosts ? (hosts.page - 1) * hosts.size : 0}
			total={hosts?.total ?? 0}
			onLeave={leaveHost}
			onSwitch={(h) => enterHost(h)}
			onStep={stepHost}
			search={searchHosts}
		/>
		<HostHeader
			host={query.host}
			{brief}
			loading={briefLoading}
			connectors={proxies}
			{catalog}
			onPivot={showInList}
			onNew={() => setQuery({ ...query, newOnly: true })}
			onFindings={onTab ? () => onTab(VULN.tab, exactToken('host', query.host)) : undefined}
			onWebAsset={onTab ? () => showHost(exactToken('host', query.host)) : undefined}
			onCopy={() => copyBranch(branchScope, hostStandIn)}
			onWordlist={() => copyWordlist(branchScope, hostStandIn)}
			onVerify={projectWide ? undefined : () => verifyBranch(hostStandIn)}
			onSend={proxies.length ? (id, kind) => sendBranch(hostStandIn, id, kind) : undefined}
			onAcross={acrossHosts}
		/>
	{:else if accountLoaded}
		<CoverageStrip
			{coverage}
			{summary}
			{projectWide}
			hidden={hideStatic ? staticTotal : 0}
			rootOnly={atEstate && hideRootOnly ? (hosts?.root_only ?? 0) : 0}
			onShowStatic={() => setHideStatic(false)}
			onShowRootOnly={() => (hideRootOnly = false)}
			onShowNew={() => setQuery({ ...query, newOnly: true })}
			gone={goneCount}
			onShowGone={projectWide ? undefined : () => (goneLens = true)}
		/>
	{/if}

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
				dimension={SurfaceDimension.ENDPOINTS}
				dimensions={endpointQuerySchema.schema.group_dimensions}
				{groupBy}
				onGroupBy={(key) => (groupBy = key)}
				sorts={atEstate ? HOST_SORTS : ENDPOINT_SORTS}
				sortKey={atEstate ? hostSort.key : sort.key}
				sortDir={atEstate ? hostSort.dir : sort.dir}
				onSort={toggleSort}
				columns={columnOptions}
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
				showGroupBy={view === 'list'}
				onShortcuts={() => (shortcutsOpen = true)}
			/>
		{/snippet}
	</FilterToolbar>

	{#if goneLens}
		<div
			class="flex flex-wrap items-center gap-2 border-b bg-muted/10 px-4 py-2 text-xs text-muted-foreground"
		>
			<History class="size-3.5 shrink-0" />
			{#if gonePage}
				<span>
					{gonePage.total.toLocaleString()}
					{gonePage.total === 1 ? 'endpoint' : 'endpoints'} from
					{gonePage.previous_scan_at
						? `the scan on ${formatShortDate(gonePage.previous_scan_at)}`
						: 'the previous scan'}
					not found in this scan.
				</span>
			{:else if goneLoading || !goneFailed}
				<Skeleton class="h-3.5 w-52" />
			{/if}
			<button
				type="button"
				class="ml-auto rounded-sm text-foreground hover:text-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
				onclick={() => (goneLens = false)}
			>
				Back to this scan
			</button>
		</div>
		{#if goneLoading && !gonePage}
			<ScrollArea orientation="horizontal">
				<TableSkeleton
					lead={ENDPOINT_LEAD_COLUMNS}
					columns={ENDPOINT_COLUMNS.filter((c) =>
						(listColumnsPref ?? DEFAULT_VISIBLE_ENDPOINT_COLUMNS).includes(c.key)
					)}
					{density}
					rows={5}
				/>
			</ScrollArea>
		{:else if !gonePage && goneFailed}
			<EmptyState
				icon={TriangleAlert}
				title="Gone endpoints not loaded"
				class="rounded-none border-0 bg-transparent py-16"
			>
				<Button size="sm" variant="outline" onclick={() => loadGone()}>Retry</Button>
			</EmptyState>
		{:else if gonePage && gonePage.items.length === 0}
			<EmptyState
				icon={History}
				title="No gone endpoints"
				class="rounded-none border-0 bg-transparent py-16"
			/>
		{:else if gonePage}
			<ListHeader
				sticky
				top={barH}
				follow={scrollRef}
				lead={ENDPOINT_LEAD_COLUMNS}
				columns={ENDPOINT_COLUMNS.filter((c) =>
					(listColumnsPref ?? DEFAULT_VISIBLE_ENDPOINT_COLUMNS).includes(c.key)
				)}
				sortKey={sort.key}
				sortDir={sort.dir}
				onSort={toggleSort}
			/>
			<ScrollArea orientation="horizontal" bind:ref={scrollRef}>
				<div class="divide-y divide-border/50 transition-opacity {goneLoading ? 'opacity-60' : ''}">
					{#each gonePage.items as e (e.id)}
						<EndpointRow
							endpoint={e}
							{terms}
							columns={listColumnsPref ?? DEFAULT_VISIBLE_ENDPOINT_COLUMNS}
							gone
							active={drawerOpen && selected?.id === e.id}
							pad={rowPad}
							onOpen={open}
							onFilter={applyDsl}
						/>
					{/each}
				</div>
			</ScrollArea>
			{#if gonePage.total > pageSize}
				<ResultsPagination
					total={gonePage.total}
					capped={gonePage.total_capped}
					page={goneIndex}
					{pageSize}
					noun={EP.noun}
					plural={EP.nounPlural}
					onPage={(p) => (goneIndex = p)}
				/>
			{/if}
		{/if}
	{:else if atEstate}
		{#if hosts?.error}
			<EmptyState
				icon={SearchX}
				title="Query did not run"
				description={hosts.error.message}
				class="rounded-none border-0 bg-transparent py-16"
			/>
		{:else if !hosts && !hostsLoading && (errored || hostsFailed)}
			{@render retryState()}
		{:else if !hostsLoading && hosts && hosts.items.length === 0}
			{@render emptyStates()}
		{:else}
			<HostTable
				page={hosts}
				loading={hostsLoading}
				searching={filtered}
				{terms}
				columns={shownColumns}
				pad={rowPad}
				cursor={hostCursor.index}
				sortKey={hostSort.key}
				sortDir={hostSort.dir}
				connectors={proxies}
				{catalog}
				onSort={toggleSort}
				onPage={(p) => (hostPage = p)}
				onEnter={(h) => enterHost(h)}
				onEnterFolder={(h, chip) => enterHost(h, chip)}
				onCopy={(node) => copyBranch(branchScope, node)}
				onWordlist={(node) => copyWordlist(branchScope, node)}
				onList={(node) => showInList(node.query)}
				onVerify={projectWide ? undefined : verifyBranch}
				onSend={proxies.length && may(Feature.BURP) ? sendBranch : undefined}
				onFilter={applyDsl}
				onShowRootOnly={() => (hideRootOnly = false)}
			/>
		{/if}
	{:else if isTree}
		{#if tree?.error}
			<EmptyState
				icon={SearchX}
				title="Query did not run"
				description={tree.error.message}
				class="rounded-none border-0 bg-transparent py-16"
			/>
		{:else if !tree && !treeLoading && (errored || treeFailed)}
			{@render retryState()}
		{:else if !treeLoading && tree && tree.nodes.length === 0}
			{@render emptyStates()}
		{:else}
			<Outline
				bind:this={outline}
				{projectId}
				{scanId}
				{tree}
				loading={treeLoading}
				merged={isMerged}
				rooted={inHost}
				{openKeys}
				filter={treeFilter}
				{terms}
				columns={shownColumns}
				pad={rowPad}
				{active}
				paused={drawerOpen}
				searching={filtered}
				selectedId={drawerOpen ? (selected?.id ?? null) : null}
				sortKey={sort.key}
				sortDir={sort.dir}
				connectors={proxies}
				{catalog}
				onSort={toggleSort}
				onOpen={open}
				onFilter={applyDsl}
				onShowInList={showInList}
				onHost={pivotHost}
				onExpandedChange={(n) => (expandedCount = n)}
				onVerify={projectWide ? undefined : verifyBranch}
				onSend={proxies.length && may(Feature.BURP) ? sendBranch : undefined}
				checked={(id) => selection.has(id)}
				onCheck={toggleCheck}
				onSelectBranch={selectBranch}
				edgeEl={headEl}
				onCrumbs={(c) => (crumbs = c)}
			/>
		{/if}
	{:else}
		<div class="flex min-w-0 flex-1 flex-col">
			{#if loading && items.length === 0 && !groupBy}
				<ScrollArea orientation="horizontal">
					<TableSkeleton lead={ENDPOINT_LEAD_COLUMNS} columns={shownColumns} {density} selectable />
				</ScrollArea>
			{:else if errored}
				{@render retryState()}
			{:else if groupBy}
				<GroupList
					set={groupSet}
					failed={groupFailed}
					onRetry={loadGroups}
					dimensions={endpointQuerySchema.schema.group_dimensions}
					noun={endpointQuerySchema.schema.noun}
					nounPlural={endpointQuerySchema.schema.noun_plural}
					loading={groupLoading}
					onPick={drillGroup}
				/>
			{:else if items.length === 0}
				{@render emptyStates()}
			{:else}
				<ListHeader
					sticky
					top={barH}
					follow={scrollRef}
					lead={ENDPOINT_LEAD_COLUMNS}
					columns={shownColumns}
					sortKey={sort.key}
					sortDir={sort.dir}
					{selectAllChecked}
					selectAllLabel="Select every endpoint on this page"
					onSelectAll={toggleSelectAll}
					onSort={toggleSort}
				/>
				<ScrollArea orientation="horizontal" bind:ref={scrollRef}>
					<div
						class="divide-y divide-border/50 transition-opacity {loading ? 'opacity-60' : ''}"
						{@attach rowCursor.track}
					>
						{#each items as e, i (e.id)}
							<div data-endpoint-row-index={i}>
								<EndpointRow
									endpoint={e}
									{terms}
									columns={visible}
									active={drawerOpen && selected?.id === e.id}
									focused={rowCursor.index === i}
									pad={rowPad}
									checked={selection.has(e.id)}
									onCheck={toggleCheck}
									onOpen={open}
									onFilter={applyDsl}
								/>
							</div>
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
					noun={EP.noun}
					plural={EP.nounPlural}
					onPage={(p) => (pageIndex = p)}
					onPageSize={(s) => {
						pageSize = s;
						pageIndex = 0;
					}}
				/>
			{/if}
		</div>
	{/if}
</Card.Root>

<ShortcutsDialog bind:open={shortcutsOpen} shortcuts={SHORTCUTS} />

<EndpointDetailSheet
	endpoint={selected}
	{projectId}
	open={drawerOpen}
	onOpenChange={(o) => (drawerOpen = o)}
	index={isList ? selectedIndex : -1}
	pageOffset={pageIndex * pageSize}
	total={isList ? total : 0}
	capped={isList && totalCapped}
	onStep={step}
	onCloseAutoFocus={rowCursor.restore}
	onFilter={applyDsl}
	onHost={onTab ? showHost : undefined}
	onReveal={reveal}
	connectors={proxies}
	{catalog}
	onSend={proxies.length ? sendEndpoint : undefined}
/>

<RowSelectionBar
	count={selection.size}
	dimension={SurfaceDimension.ENDPOINTS}
	{projectId}
	{scanId}
	copy={[
		{ label: 'URLs', values: () => selection.rows().map((e) => e.url) },
		{ label: 'paths', values: () => [...new Set(selection.rows().map((e) => e.path))] },
		{ label: 'web assets', values: () => [...new Set(selection.rows().map((e) => e.host))] }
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
				{catalog}
				count={Math.min(selection.size, MAX_HANDOFF)}
				variant="ghost"
				onSend={sendSelection}
			/>
		{/if}
	{/snippet}
</RowSelectionBar>

<LaunchDialog
	open={rescanOptionsFor !== null}
	rescan={rescanOptionsFor
		? {
				selection: rescanOptionsFor,
				dimension: SurfaceDimension.ENDPOINTS,
				targetType,
				seedKind: seedKindFor(rechecks.schema, SurfaceDimension.ENDPOINTS),
				assets: [],
				queryLabel: queryLabel()
			}
		: null}
	onClose={() => (rescanOptionsFor = null)}
/>
