<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { RowCursor } from './table/row-cursor.svelte';
	import ShortcutsDialog, { type Shortcut } from '$lib/components/shortcuts-dialog.svelte';
	import { page as appPage } from '$app/state';
	import { onDestroy, untrack } from 'svelte';
	import { SvelteSet, SvelteURLSearchParams } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import X from '@lucide/svelte/icons/x';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import SearchX from '@lucide/svelte/icons/search-x';
	import Network from '@lucide/svelte/icons/network';
	import Settings2 from '@lucide/svelte/icons/settings-2';

	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import EmptyState from '$lib/components/empty-state.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';

	import QueryBar from './query-bar/query-bar.svelte';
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
	import ResultsPagination from './table/results-pagination.svelte';
	import SelectionBar from './table/selection-bar.svelte';
	import RowSelectionBar from './table/row-selection-bar.svelte';
	import RescanAction from './table/rescan-action.svelte';
	import type { SeedPick, SeedSelection } from '$lib/types/recheck';
	import GroupList from './table/group-list.svelte';
	import FilterToolbar from './table/filter-toolbar.svelte';
	import ViewControls from './table/view-controls.svelte';
	import type { FacetSpec, SignalSpec } from './table/filter-toolbar';
	import { holdsNew, newSignal, overlaps, withNew } from './table/suggestions';
	import { createSuggestions } from './table/suggestions.svelte';
	import IpRow from './ips/ip-row.svelte';
	import IpDetailSheet from './ip-detail-sheet.svelte';
	import { IP_COLUMNS, IP_LEAD_COLUMNS, DEFAULT_VISIBLE_IP_COLUMNS } from './ips/columns';

	import { ipsApi } from '$lib/api/scan-results';
	import { servicesOn } from '$lib/utilities/service-lookup';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import { seedKindFor, selectionLabel } from '$lib/utilities/rechecks';
	import { rechecks } from '$lib/stores/rechecks.svelte';
	import { startRescan } from '$lib/utilities/rechecks';
	import { SURFACE, SurfaceDimension, type ResultTab } from '$lib/config/surface';
	import { ipQuerySchema } from '$lib/stores/query-schema.svelte';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import {
		hideLabel,
		excludeToken,
		appendTokens,
		appendToken,
		filterToken,
		type Facet,
		type IpGroupRead
	} from '$lib/utilities/scan-insights';
	import {
		compileIpQuery,
		emptyIpQuery,
		ipActiveFacetCount,
		ipQueryChips,
		EMPTY_IP_FACETS,
		IP_EXPOSURE_TABS,
		IP_SORTS,
		type IpFacetSet,
		type IpQuery
	} from '$lib/utilities/ip-groups';
	import type { QueryError, QueryGroups, QueryLeads } from '$lib/types/asset-query';
	import { RESULTS_PAGE_SIZE, SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { afterPause } from '$lib/utilities/debounce';
	import { UrlSync, onPopSearch } from '$lib/utilities/url-history.svelte';
	import { LiveRefresh } from '$lib/utilities/live-results';
	import { TabCounts } from '$lib/utilities/tab-counts.svelte';

	interface Props {
		scanId: string;
		projectWide?: boolean;
		targetType?: string;
		projectId: string;
		active?: boolean;
		revision?: number;
		onTab?: (tab: ResultTab, filter?: string) => void;
		onScanTotal?: (total: number) => void;
		query?: IpQuery;
	}

	let {
		scanId,
		projectWide = false,
		targetType = '',
		projectId,
		active = true,
		revision = 0,
		onTab,
		onScanTotal,
		query = $bindable({
			...emptyIpQuery(),
			search: appPage.url.searchParams.get('ip_q') ?? ''
		})
	}: Props = $props();

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const SVC = SURFACE[SurfaceDimension.SERVICES];

	const IP = SURFACE[SurfaceDimension.IPS];

	let ready = $derived(Boolean(projectId) && (projectWide || Boolean(scanId)));

	const DEFAULT_SORT = { key: 'hosts', dir: -1 as const };

	const initial = appPage.url.searchParams;
	const initialSort = initial.get('ip_sort')?.split(':') ?? [];
	let pendingIp = initial.get('ip');

	let visiblePref = $state<string[] | null>(readPref(STORAGE_KEYS.ipsColumns, null));
	let density = $state<Density>(asDensity(readPref(STORAGE_KEYS.ipsDensity, DEFAULT_DENSITY)));
	let pageSize = $state<number>(readPref(STORAGE_KEYS.ipsPageSize, RESULTS_PAGE_SIZE));
	let sort = $state<{ key: string; dir: 1 | -1 }>(
		initialSort[0]
			? { key: initialSort[0], dir: initialSort[1] === 'desc' ? -1 : 1 }
			: { ...DEFAULT_SORT }
	);
	let pageIndex = $state(Math.max(0, Number(initial.get('ip_page') ?? 1) - 1));

	let items = $state<IpGroupRead[]>([]);
	let total = $state(0);
	let totalCapped = $state(false);
	let queryError = $state<QueryError | null>(null);
	let queryReady = $state(true);
	let loading = $state(true);
	let refreshing = $state(false);
	let errored = $state(false);
	let loadError = $state<string | null>(null);
	let facets = $state<IpFacetSet>(EMPTY_IP_FACETS);
	let facetsLoaded = $state(false);
	let leadSet = $state<QueryLeads | null>(null);
	let groupBy = $state<string>(initial.get('ip_group') ?? '');
	let groupSet = $state<QueryGroups | null>(null);
	let groupFailed = $state(false);
	let groupLoading = $state(false);
	let groupReq = 0;

	let selected = $state<IpGroupRead | null>(null);
	let drawerOpen = $state(false);
	const rows = new RowCursor('data-ip-row-index');
	let shortcutsOpen = $state(false);
	let queryBar = $state<ReturnType<typeof QueryBar> | null>(null);
	let pendingSelect: 'first' | 'last' | null = null;
	const checkedIps = new SvelteSet<string>();

	let seen = $state(false);
	$effect(() => {
		if (active) seen = true;
	});

	let scanTotal = $derived(facets.exposure.reduce((n, f) => n + f.count, 0));
	let pageCount = $derived(Math.max(1, Math.ceil(total / pageSize)));
	let selectedIndex = $derived(selected ? items.findIndex((g) => g.ip === selected?.ip) : -1);
	let visible = $derived(
		visiblePref ?? DEFAULT_VISIBLE_IP_COLUMNS.filter((k) => k !== 'ports' || facets.port.length > 0)
	);
	let allColumns = $derived(withTarget(IP_COLUMNS, projectWide));
	let chosenColumns = $derived(
		allColumns.filter((c) => visible.includes(c.key) || c.key === 'target')
	);
	let tableWidth = $state(0);
	let shownColumns = $derived(fitColumns(chosenColumns, tableWidth, IP_LEAD_COLUMNS, true));
	let foldedColumns = $derived(
		chosenColumns.filter((c) => !shownColumns.includes(c)).map((c) => c.key)
	);
	let checkedCount = $derived(items.filter((g) => checkedIps.has(g.ip)).length);
	let selectAllChecked = $derived(selectAllState(checkedCount, items.length));
	let filtered = $derived(ipActiveFacetCount(query) > 0 || !!query.search);
	let chips = $derived(ipQueryChips(query, facets));
	const listFacet = (
		key: 'asn' | 'country' | 'port' | 'service',
		label: string,
		list: Facet[]
	): FacetSpec => ({
		key,
		label,
		options: list,
		selected: query[key],
		onChange: (next) => setQuery({ ...query, [key]: next }),
		loading: !facetsLoaded
	});
	let toolbarFacets = $derived.by((): FacetSpec[] =>
		[
			listFacet('asn', 'Network', facets.asn),
			listFacet('country', 'Country', facets.country),
			listFacet('port', 'Port', facets.port),
			listFacet('service', 'Service', facets.service)
		].filter((f) => f.loading || f.options.length || f.selected.length)
	);
	let toolbarSignals = $derived.by((): SignalSpec[] => [
		newSignal(query.search, (search) => setQuery({ ...query, search })),
		{
			key: 'sensitive',
			label: 'Sensitive',
			on: query.sensitiveOnly,
			onToggle: () => setQuery({ ...query, sensitiveOnly: !query.sensitiveOnly })
		},
		{
			key: 'hosted',
			label: 'Has web assets',
			on: query.hostedOnly,
			onToggle: () => setQuery({ ...query, hostedOnly: !query.hostedOnly })
		},
		{
			key: 'nocdn',
			label: 'No CDN',
			on: query.cdn === 'no',
			onToggle: () => setQuery({ ...query, cdn: query.cdn === 'no' ? 'any' : 'no' })
		},
		{
			key: 'v6',
			label: 'IPv6',
			on: query.version === 6,
			onToggle: () => setQuery({ ...query, version: query.version === 6 ? 0 : 6 })
		}
	]);
	const leadSuggestions = createSuggestions({
		leads: () => leadSet?.leads ?? [],
		search: () => query.search,
		onSearch: (search) => setQuery({ ...query, search }),
		overlapping: () =>
			overlaps([
				[/\basn:|\bnetwork/, query.asn.length > 0],
				[/\bcountry:/, query.country.length > 0],
				[/\bport:/, query.port.length > 0],
				[/\bservice:/, query.service.length > 0],
				[/\bis:cdn\b/, query.cdn !== 'any'],
				[/\bis:v6\b|\bversion:/, query.version !== 0],
				[/\bis:web\b|\bhosts/, query.hostedOnly],
				[/\bis:sensitive\b/, query.sensitiveOnly],
				[/\bexposure:/, query.exposure.length > 0],
				[/\bis:new\b|\bseen:/, holdsNew(query.search)]
			]),
		total: () => total,
		leadTotal: () => leadSet?.total ?? null,
		ready: () => ready,
		scope: () => `${projectId}:${scanId}:${leadSig}`,
		count: (queries) => ipsApi.counts(projectId, scanId, queries, leadFilter)
	});
	let toolbarExtras = $derived([
		...leadSuggestions.applied,
		...(query.cdn === 'yes'
			? [{ id: 'cdn', label: 'Behind CDN', onRemove: () => setQuery({ ...query, cdn: 'any' }) }]
			: []),
		...(query.version === 4
			? [{ id: 'v4', label: 'IPv4', onRemove: () => setQuery({ ...query, version: 0 }) }]
			: [])
	]);
	function clearFilters() {
		setQuery({
			...emptyIpQuery(),
			search: withNew(leadSuggestions.cleared(), false),
			exposure: query.exposure
		});
	}
	let rowPad = $derived(rowPadding(density));
	let term = $derived(query.search.trim().includes(':') ? '' : query.search.trim());
	let exposureTab = $derived(
		query.exposure.length === 0 ? 'all' : query.exposure.length === 1 ? query.exposure[0] : ''
	);
	const tabCounts = new TabCounts();
	let tabQuery = $derived({ ...query, exposure: [] });
	let tabFiltered = $derived(ipActiveFacetCount(tabQuery) > 0 || !!tabQuery.search.trim());
	let exposureCounts = $derived.by(() => {
		if (tabFiltered) return tabCounts.counts;
		if (!facetsLoaded) return null;
		const m: Record<string, number> = { all: scanTotal };
		for (const f of facets.exposure) m[f.value] = f.count;
		return m;
	});

	$effect(() => {
		if (visiblePref) writePref(STORAGE_KEYS.ipsColumns, visiblePref);
	});
	$effect(() => writePref(STORAGE_KEYS.ipsDensity, density));
	$effect(() => writePref(STORAGE_KEYS.ipsPageSize, pageSize));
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
		const filter = compileIpQuery(query, sort.key, sort.dir, pageIndex * pageSize, pageSize);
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
			const res = await ipsApi.search(projectId, scanId, filter);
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
			} else if (pendingIp) {
				const ip = pendingIp;
				pendingIp = null;
				const hit = items.find((g) => g.ip === ip);
				if (hit) open(hit);
				else openIp(ip);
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

	let exportFilters = $derived(
		compileIpQuery(query, sort.key, sort.dir, 0, 1) as unknown as Record<string, unknown>
	);
	let leadFilter = $derived(compileIpQuery({ ...query, search: '' }, 'ip', 1, 0, 1));
	let leadSig = $derived(JSON.stringify(leadFilter));
	let leadFilterWithQuery = $derived({ ...leadFilter, q: query.search.trim() || null });
	let groupSig = $derived(groupBy ? JSON.stringify(leadFilterWithQuery) + groupBy : '');
	let loadedLeadSig = '';

	async function loadLeads() {
		const sig = leadSig;
		loadedLeadSig = sig;
		try {
			const res = await ipsApi.leads(projectId, scanId, leadFilter);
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
			const res = await ipsApi.groups(projectId, scanId, groupBy, leadFilterWithQuery);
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
		try {
			facets = await ipsApi.facets(projectId, scanId);
			onScanTotal?.(facets.exposure.reduce((n, f) => n + f.count, 0));
			facetsLoaded = true;
		} catch {
			if (!facetsLoaded) facets = EMPTY_IP_FACETS;
		}
	}

	async function refresh(quiet = false) {
		refreshing = !quiet;
		try {
			if (!quiet) loadedLeadSig = '';
			tabCounts.refresh();
			leadSuggestions.refresh();
			await Promise.all([runSearch(), loadFacets(), loadGroups()]);
		} finally {
			if (!quiet) refreshing = false;
		}
	}

	const liveRefresh = new LiveRefresh(() => refresh(true));
	$effect(() => {
		liveRefresh.notify(revision, active);
	});
	onDestroy(() => liveRefresh.stop());
	onDestroy(() => tabCounts.clear());

	$effect(() => {
		const filter = compileIpQuery(tabQuery, 'ip', 1, 0, 1);
		const key = `${projectId}|${scanId}|${JSON.stringify(filter)}`;
		const filtered = tabFiltered;
		if (!ready || !seen || !queryReady) return;
		untrack(() => {
			if (filtered) tabCounts.track(key, () => ipsApi.tabs(projectId, scanId, filter));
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
			set('ip_q', query.search || null);
			set('ip_group', groupBy || null);
			set('ip_page', pageIndex > 0 ? String(pageIndex + 1) : null);
			set(
				'ip_sort',
				sort.key !== DEFAULT_SORT.key || sort.dir !== DEFAULT_SORT.dir
					? `${sort.key}:${sort.dir === 1 ? 'asc' : 'desc'}`
					: null
			);
			set('ip', drawerOpen && selected ? selected.ip : null);
			urlSync.write(sp);
		} catch {
			// ignore
		}
	}
	const urlSync = new UrlSync(['ip_q', 'ip_group']);

	function restoreUrl(sp: URLSearchParams) {
		const search = sp.get('ip_q') ?? '';
		if (search !== query.search) query = { ...query, search };
		const group = sp.get('ip_group') ?? '';
		if (group !== groupBy) groupBy = group;
		const [sortKey, sortDir] = sp.get('ip_sort')?.split(':') ?? [];
		const nextSort = sortKey
			? { key: sortKey, dir: (sortDir === 'desc' ? -1 : 1) as 1 | -1 }
			: { ...DEFAULT_SORT };
		if (nextSort.key !== sort.key || nextSort.dir !== sort.dir) sort = nextSort;
		const nextPage = Math.max(0, Number(sp.get('ip_page') ?? 1) - 1);
		if (nextPage !== pageIndex) pageIndex = nextPage;
		if (drawerOpen && !sp.get('ip')) drawerOpen = false;
	}
	$effect(() => onPopSearch(restoreUrl));
	$effect(() => {
		void query.search;
		void groupBy;
		void pageIndex;
		void sort.key;
		void sort.dir;
		void drawerOpen;
		void selected?.ip;
		if (!seen || !active) return;
		untrack(syncUrl);
	});

	function open(g: IpGroupRead) {
		selected = g;
		drawerOpen = true;
	}
	async function openIp(ip: string) {
		const hit = items.find((g) => g.ip === ip);
		if (hit) return open(hit);
		try {
			const res = await ipsApi.search(
				projectId,
				scanId,
				compileIpQuery({ ...emptyIpQuery(), search: filterToken('ip', ip) }, 'ip', 1, 0, 5)
			);
			const exact = res.items.find((g) => g.ip === ip);
			if (exact) open(exact);
			else toast.error('Address not found');
		} catch {
			toast.error('Address not loaded');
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
	function toggleCheck(ip: string) {
		if (checkedIps.has(ip)) checkedIps.delete(ip);
		else checkedIps.add(ip);
	}
	function toggleSelectAll() {
		if (checkedCount === items.length) checkedIps.clear();
		else for (const g of items) checkedIps.add(g.ip);
	}
	function toggleCol(key: string) {
		visiblePref = visible.includes(key) ? visible.filter((k) => k !== key) : [...visible, key];
	}
	let hideOptions = $derived([
		{
			label: hideLabel([...checkedIps], IP.nounPlural),
			tokens: () => [...checkedIps].map((ip) => excludeToken('ip', ip))
		}
	]);

	function setQuery(q: IpQuery) {
		query = q;
		pageIndex = 0;
	}
	function setExposureTab(key: string) {
		setQuery({ ...query, exposure: key === 'all' ? [] : [key] });
	}
	function drillGroup(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		groupBy = '';
	}
	function applyDsl(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		drawerOpen = false;
	}
	function showHosts(filter: string) {
		drawerOpen = false;
		syncUrl();
		onTab?.(WEB.tab, filter);
	}
	function showServices(filter: string) {
		drawerOpen = false;
		syncUrl();
		onTab?.(SVC.tab, filter);
	}
	const SHORTCUTS: Shortcut[] = [
		['j / k', `Move between ${IP.nounPlural}, also in the open sheet`],
		['Enter', `Open the ${IP.noun}`],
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
		if (!items.length) return;
		if (e.key === 'Enter' && onControl(e.target, '[data-ip-row-index]')) return;
		rows.keys(e, items.length, (i) => open(items[i]));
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

	function pickOf(ip: string): SeedPick {
		return scanId ? { value: ip, scan_id: scanId } : { value: ip };
	}

	function pickedSelection(): SeedSelection {
		return { dimension: SurfaceDimension.IPS, picks: [...checkedIps].map(pickOf) };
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
		} = compileIpQuery(query, 'ip', 1, 0, 1);
		return {
			dimension: SurfaceDimension.IPS,
			query: { filter, scan_ids: scanId ? [scanId] : [] }
		};
	}

	async function run(sel: SeedSelection) {
		if (rescanBusy) return;
		rescanBusy = true;
		const ok = await startRescan(projectId, sel);
		if (ok) checkedIps.clear();
		rescanBusy = false;
	}

	async function rescanSelection() {
		if (checkedIps.size) await run(pickedSelection());
	}

	async function rescanAllMatching() {
		await run(querySelection());
	}

	let rescanOptionsFor = $state<SeedSelection | null>(null);

	function openRescanOptions() {
		if (checkedIps.size) rescanOptionsFor = pickedSelection();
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
		store={ipQuerySchema}
		recentsKey={IP.recentsKey}
		hint="is:sensitive not cdn:yes"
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
</div>

<Card.Root
	class="gap-0 overflow-clip rounded-t-none border-t-0 py-0"
	{@attach trackWidth((w) => (tableWidth = w))}
>
	<div class="border-b px-2">
		<CountTabs
			tabs={IP_EXPOSURE_TABS}
			value={exposureTab}
			counts={exposureCounts}
			capped={tabFiltered ? tabCounts.capped : null}
			onChange={setExposureTab}
		/>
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
				dimension={SurfaceDimension.IPS}
				dimensions={ipQuerySchema.schema.group_dimensions}
				{groupBy}
				onGroupBy={(key) => (groupBy = key)}
				sorts={IP_SORTS}
				sortKey={sort.key}
				sortDir={sort.dir}
				onSort={toggleSort}
				columns={IP_COLUMNS}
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
				onShortcuts={() => (shortcutsOpen = true)}
			/>
		{/snippet}
	</FilterToolbar>

	{#if !groupBy}
		<SelectionBar
			noun={IP.noun}
			nounPlural={IP.nounPlural}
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

	{#if loading && items.length === 0 && !groupBy}
		<ScrollArea orientation="horizontal">
			<TableSkeleton lead={IP_LEAD_COLUMNS} columns={shownColumns} {density} selectable />
		</ScrollArea>
	{:else if errored}
		<EmptyState
			icon={TriangleAlert}
			title="Addresses not loaded"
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
			dimensions={ipQuerySchema.schema.group_dimensions}
			noun={ipQuerySchema.schema.noun}
			nounPlural={ipQuerySchema.schema.noun_plural}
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
		{:else if filtered}
			<EmptyState
				icon={SearchX}
				title="No addresses match"
				class="rounded-none border-0 bg-transparent py-16"
			>
				<Button size="sm" variant="outline" onclick={() => setQuery(emptyIpQuery())}>
					<X class="h-4 w-4" /> Clear filters
				</Button>
			</EmptyState>
		{:else}
			<EmptyState
				icon={Network}
				title={projectWide ? 'No addresses' : 'No addresses in this scan'}
				class="rounded-none border-0 bg-transparent py-16"
			/>
		{/if}
	{:else}
		<ListHeader
			sticky
			top={barH}
			follow={scrollRef}
			lead={IP_LEAD_COLUMNS}
			columns={shownColumns}
			{selectAllChecked}
			selectAllLabel="Select all addresses on this page"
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
				{#each items as g, i (g.ip)}
					<IpRow
						group={g}
						index={i}
						{term}
						columns={shownColumns}
						checked={checkedIps.has(g.ip)}
						onCheck={toggleCheck}
						selected={drawerOpen && selected?.ip === g.ip}
						focused={rows.index === i}
						pad={rowPad}
						onOpen={open}
						onFilter={applyDsl}
						onHosts={showHosts}
						onServices={showServices}
						loadServices={(ip) => servicesOn(projectId, scanId, 'ip', ip)}
						recheck={rechecks.latest(scanId, g.ip)}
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
			noun={IP.noun}
			plural={IP.nounPlural}
			onPage={(p) => (pageIndex = p)}
			onPageSize={(s) => {
				pageSize = s;
				pageIndex = 0;
			}}
		/>
	{/if}
</Card.Root>

<RowSelectionBar
	count={checkedIps.size}
	dimension={SurfaceDimension.IPS}
	{projectId}
	{scanId}
	copy={[{ label: IP.nounPlural, values: () => [...checkedIps] }]}
	hide={hideOptions}
	onHide={(tokens) => {
		setQuery({ ...query, search: appendTokens(query.search, tokens) });
		checkedIps.clear();
	}}
	ids={() => [...checkedIps]}
	{exportFilters}
	onDeleted={() => {
		checkedIps.clear();
		void refresh();
	}}
	onClear={() => checkedIps.clear()}
>
	{#snippet actions()}
		{#if may(Feature.SCANS)}
			<RescanAction
				count={checkedIps.size}
				dimension={SurfaceDimension.IPS}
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

<ShortcutsDialog bind:open={shortcutsOpen} shortcuts={SHORTCUTS} />

<IpDetailSheet
	group={selected}
	open={drawerOpen}
	onOpenChange={(o) => (drawerOpen = o)}
	index={selectedIndex}
	pageOffset={pageIndex * pageSize}
	{total}
	onStep={step}
	onCloseAutoFocus={rows.restore}
	onFilter={applyDsl}
	onHosts={showHosts}
	onServices={showServices}
/>

<LaunchDialog
	open={rescanOptionsFor !== null}
	rescan={rescanOptionsFor
		? {
				selection: rescanOptionsFor,
				dimension: SurfaceDimension.IPS,
				targetType,
				seedKind: seedKindFor(rechecks.schema, SurfaceDimension.IPS),
				assets: rescanOptionsFor.picks?.map((pick) => pick.value) ?? [],
				queryLabel: rescanOptionsFor.query ? queryLabel() : undefined
			}
		: null}
	onClose={() => {
		rescanOptionsFor = null;
		checkedIps.clear();
	}}
/>
