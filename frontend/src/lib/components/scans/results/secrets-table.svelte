<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { RowCursor } from './table/row-cursor.svelte';
	import ShortcutsDialog, { type Shortcut } from '$lib/components/shortcuts-dialog.svelte';
	import { keyTaken, topLayer } from '$lib/utilities/layers';
	import { page as appPage } from '$app/state';
	import { onDestroy, untrack } from 'svelte';
	import { SvelteURLSearchParams } from 'svelte/reactivity';
	import SearchX from '@lucide/svelte/icons/search-x';
	import KeyRound from '@lucide/svelte/icons/key-round';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import X from '@lucide/svelte/icons/x';

	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import QueryBar from './query-bar/query-bar.svelte';
	import ResultsPagination from './table/results-pagination.svelte';
	import ViewControls from './table/view-controls.svelte';
	import FilterToolbar from './table/filter-toolbar.svelte';
	import type { SignalSpec } from './table/filter-toolbar';
	import { overlaps, tokenRule } from './table/suggestions';
	import { createSuggestions } from './table/suggestions.svelte';
	import GroupList from './table/group-list.svelte';
	import { inPopover, onControl, readPref, selectAllState, writePref } from './table/columns';
	import RowSelectionBar from './table/row-selection-bar.svelte';
	import { RowSelection } from './table/selection.svelte';
	import SecretListHeader from './secrets/secret-list-header.svelte';
	import SecretRow from './secrets/secret-row.svelte';
	import SecretDetailSheet from './secrets/secret-detail-sheet.svelte';
	import CoverageStrip from './secrets/coverage-strip.svelte';
	import { SECRET_SORTS, secretSkeletonColumns } from './secrets/columns';

	import { secretsApi } from '$lib/api/scan-results';
	import { secretQuerySchema } from '$lib/stores/query-schema.svelte';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import {
		hideLabel,
		excludeToken,
		appendTokens,
		appendToken,
		holdsClause,
		withoutToken,
		type Facet
	} from '$lib/utilities/scan-insights';
	import { RESULTS_PAGE_SIZE, SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { UrlSync, onPopSearch } from '$lib/utilities/url-history.svelte';
	import { LiveRefresh } from '$lib/utilities/live-results';
	import { ALL_TAB, TabCounts, countTabs, withTab } from '$lib/utilities/tab-counts.svelte';
	import { STATE_TABS } from '$lib/config/secrets';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { secretGroupFrom, secretGroupings } from '$lib/utilities/secrets';
	import type { QueryError, QueryGroups } from '$lib/types/asset-query';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import type {
		SecretCoverage,
		SecretDetail,
		SecretFacets,
		SecretFilter,
		SecretRead
	} from '$lib/types/secret';

	interface Props {
		scanId: string;
		projectId: string;
		projectWide?: boolean;
		active?: boolean;
		revision?: number;
		onScanTotal?: (total: number) => void;
		onSearch?: (query: string) => void;
	}

	let {
		scanId,
		projectId,
		projectWide = false,
		active = true,
		revision = 0,
		onScanTotal,
		onSearch
	}: Props = $props();

	const SEC = SURFACE[SurfaceDimension.SECRETS];
	const EMPTY_FACETS: SecretFacets = {
		state: [],
		group: [],
		kind: [],
		vendor: [],
		source: [],
		subject: []
	};
	const DEFAULT_SORT = { key: 'state', dir: -1 as const };
	const QUICK_FILTERS = [
		{ token: 'is:exposed', label: 'Exposed' },
		{ token: 'is:new', label: 'New' },
		{ token: 'group:cloud', label: 'Cloud' },
		{ token: 'secret:email', label: 'Emails' },
		{ token: 'is:shared', label: 'On many web assets' }
	];

	const initial = appPage.url.searchParams;
	const initialSort = initial.get('sec_sort')?.split(':') ?? [];

	let search = $state(initial.get('sec_q') ?? '');
	let groupBy = $state<string>(secretGroupFrom(initial.get('sec_group'), may(Feature.SECRETS)));
	let groupDimensions = $derived(
		secretGroupings(secretQuerySchema.schema.group_dimensions, may(Feature.SECRETS))
	);
	let queryBar = $state<ReturnType<typeof QueryBar> | null>(null);
	let sideLoaded = $state(false);
	let sideFailed = $state(false);
	let pageSize = $state<number>(readPref(STORAGE_KEYS.secretPageSize, RESULTS_PAGE_SIZE));
	let sort = $state<{ key: string; dir: 1 | -1 }>(
		initialSort[0]
			? { key: initialSort[0], dir: initialSort[1] === 'desc' ? -1 : 1 }
			: { ...DEFAULT_SORT }
	);
	let pageIndex = $state(Math.max(0, Number(initial.get('sec_page') ?? 1) - 1));

	let items = $state<SecretRead[]>([]);
	let total = $state(0);
	let totalCapped = $state(false);
	let queryError = $state<QueryError | null>(null);
	let queryReady = $state(true);
	let loading = $state(true);
	let refreshing = $state(false);
	let errored = $state(false);
	let loadError = $state<string | null>(null);
	let facets = $state<SecretFacets>(EMPTY_FACETS);
	let coverage = $state<SecretCoverage | null>(null);

	let groupSet = $state<QueryGroups | null>(null);
	let groupLoading = $state(false);
	let groupFailed = $state(false);

	let selected = $state<SecretDetail | null>(null);
	let detailFailed = $state(false);
	let drawerOpen = $state(false);
	let selectedIndex = $derived(selected ? items.findIndex((r) => r.id === selected?.id) : -1);
	let pendingSelect: 'first' | 'last' | null = null;
	let barH = $state(0);
	const selection = new RowSelection<SecretRead>();

	let ready = $derived(Boolean(projectId) && (projectWide || Boolean(scanId)));
	let seen = $state(false);
	$effect(() => {
		if (active) seen = true;
	});

	let pageCount = $derived(Math.max(1, Math.ceil(total / pageSize)));
	let checkedCount = $derived(selection.countOn(items));
	let selectAllChecked = $derived(selectAllState(checkedCount, items.length));
	let term = $derived(search.trim().includes(':') ? '' : search.trim());
	let filtered = $derived(Boolean(search.trim()));
	const tabCounts = new TabCounts();
	let tabSearch = $derived(withTab(search, 'state', ALL_TAB));
	let stateCounts = $derived.by(() => {
		if (tabSearch) return tabCounts.counts;
		if (!sideLoaded) return null;
		const out: Record<string, number> = { all: coverage?.secrets ?? 0 };
		for (const f of facets.state) out[f.key] = f.count;
		return out;
	});
	let stateTab = $derived.by(() => {
		const m = search.match(/(?:^|\s)state:([a-z]+)(?:\s|$)/);
		return m ? m[1] : 'all';
	});
	let exportFilters = $derived({
		q: search.trim() || null,
		sort: sort.key,
		direction: sort.dir === -1 ? 'desc' : 'asc'
	} as unknown as Record<string, unknown>);
	let barFacets = $derived<Record<string, Facet[]>>({
		state: facets.state.map((f) => ({ value: f.key, label: f.label, count: f.count })),
		group: facets.group.map((f) => ({ value: f.key, label: f.label, count: f.count })),
		secret: facets.kind.map((f) => ({ value: f.key, label: f.label, count: f.count })),
		kind: facets.kind.map((f) => ({ value: f.key, label: f.label, count: f.count })),
		vendor: facets.vendor.map((f) => ({ value: f.key, label: f.label, count: f.count })),
		source: facets.source.map((f) => ({ value: f.key, label: f.label, count: f.count })),
		subject: facets.subject.map((f) => ({ value: f.key, label: f.label, count: f.count }))
	});

	$effect(() => writePref(STORAGE_KEYS.secretPageSize, pageSize));

	let reqId = 0;
	let groupReq = 0;
	let sideReq = 0;
	let timer: ReturnType<typeof setTimeout> | null = null;

	function filterOf(): SecretFilter {
		return {
			q: search.trim() || undefined,
			limit: pageSize,
			offset: pageIndex * pageSize,
			sort: sort.key,
			direction: sort.dir === -1 ? 'desc' : 'asc'
		};
	}

	async function runSearch() {
		if (!ready || !queryReady) return;
		const mine = ++reqId;
		refreshing = items.length > 0;
		const filter = filterOf();
		try {
			const result = await secretsApi.search(projectId, scanId, filter);
			if (mine !== reqId) return;
			queryError = result.error ?? null;
			items = result.error ? [] : result.items;
			total = result.error ? 0 : result.total;
			totalCapped = result.total_capped;
			errored = false;
			if (!result.error && filter.q) queryBar?.remember(filter.q);
			const edge = pendingSelect === 'first' ? items[0] : items.at(-1);
			if (pendingSelect && edge) void openRow(edge);
			pendingSelect = null;
		} catch (e) {
			pendingSelect = null;
			if (mine !== reqId) return;
			errored = true;
			loadError = e instanceof Error ? e.message : null;
			items = [];
			total = 0;
		} finally {
			if (mine === reqId) {
				loading = false;
				refreshing = false;
			}
		}
	}

	async function loadGroups() {
		const mine = ++groupReq;
		if (!groupBy || !ready) {
			groupSet = null;
			return;
		}
		groupLoading = true;
		groupFailed = false;
		try {
			const result = await secretsApi.groups(projectId, scanId, groupBy, {
				q: search.trim() || undefined
			});
			if (mine === groupReq) groupSet = result;
		} catch {
			if (mine === groupReq) groupFailed = true;
		} finally {
			if (mine === groupReq) groupLoading = false;
		}
	}

	function schedule() {
		if (timer) clearTimeout(timer);
		timer = setTimeout(() => {
			timer = null;
			void runSearch();
			void loadGroups();
		}, SEARCH_DEBOUNCE_MS);
	}

	async function loadSide() {
		if (!ready) return;
		const mine = ++sideReq;
		try {
			const [f, c] = await Promise.all([
				secretsApi.facets(projectId, scanId),
				secretsApi.coverage(projectId, scanId)
			]);
			if (mine !== sideReq) return;
			facets = f;
			coverage = c;
			sideLoaded = true;
			sideFailed = false;
			onScanTotal?.(c.secrets);
		} catch {
			if (mine === sideReq) sideFailed = true;
		}
	}

	const live = new LiveRefresh(() => {
		tabCounts.refresh();
		void runSearch();
		void loadSide();
		void loadGroups();
	});
	$effect(() => {
		const tick = revision;
		untrack(() => live.notify(tick, active && seen));
	});
	onDestroy(() => live.stop());
	onDestroy(() => tabCounts.clear());

	$effect(() => {
		const base = tabSearch;
		const key = `${projectId}|${scanId}|${base}`;
		if (!ready || !seen || !queryReady) return;
		untrack(() => {
			if (!base) {
				tabCounts.clear();
				return;
			}
			const queries = Object.fromEntries(
				STATE_TABS.map((t) => [t.key, withTab(base, 'state', t.key)])
			);
			tabCounts.track(key, () =>
				countTabs(queries, (q) => secretsApi.counts(projectId, scanId, q))
			);
		});
	});

	let primed = false;
	$effect(() => {
		const key = `${projectId}|${scanId}|${projectWide}|${seen}`;
		if (!ready || !seen) return;
		untrack(() => {
			void key;
			if (!primed) {
				primed = true;
				void secretQuerySchema.load();
				void loadSide();
			}
			void runSearch();
			void loadGroups();
		});
	});

	let primedGroup = false;
	$effect(() => {
		void groupBy;
		if (!primedGroup) {
			primedGroup = true;
			return;
		}
		untrack(() => {
			syncUrl();
			void loadGroups();
		});
	});

	function syncUrl() {
		const params = new SvelteURLSearchParams(location.search);
		if (search.trim()) params.set('sec_q', search.trim());
		else params.delete('sec_q');
		if (pageIndex > 0) params.set('sec_page', String(pageIndex + 1));
		else params.delete('sec_page');
		if (groupBy) params.set('sec_group', groupBy);
		else params.delete('sec_group');
		if (sort.key !== DEFAULT_SORT.key || sort.dir !== DEFAULT_SORT.dir) {
			params.set('sec_sort', `${sort.key}:${sort.dir === -1 ? 'desc' : 'asc'}`);
		} else params.delete('sec_sort');
		urlSync.write(params);
	}
	const urlSync = new UrlSync(['sec_q', 'sec_group'], true);
	$effect(() => onSearch?.(search.trim()));

	function restoreUrl(sp: URLSearchParams) {
		const nextSearch = sp.get('sec_q') ?? '';
		const searchChanged = nextSearch !== search;
		const before = `${sort.key}:${sort.dir}:${pageIndex}`;
		search = nextSearch;
		const group = secretGroupFrom(sp.get('sec_group'), may(Feature.SECRETS));
		if (group !== groupBy) groupBy = group;
		const [sortKey, sortDir] = sp.get('sec_sort')?.split(':') ?? [];
		const nextSort = sortKey
			? { key: sortKey, dir: (sortDir === 'desc' ? -1 : 1) as 1 | -1 }
			: { ...DEFAULT_SORT };
		if (nextSort.key !== sort.key || nextSort.dir !== sort.dir) sort = nextSort;
		const nextPage = Math.max(0, Number(sp.get('sec_page') ?? 1) - 1);
		if (nextPage !== pageIndex) pageIndex = nextPage;
		if (searchChanged) schedule();
		else if (before !== `${sort.key}:${sort.dir}:${pageIndex}`) void runSearch();
	}
	$effect(() => onPopSearch(restoreUrl));

	function valuesLabel(n: number): string {
		return n === 1 ? 'sightings of this value' : `${formatCount(n)} values`;
	}

	let hideOptions = $derived([
		{
			label: valuesLabel(new Set(selection.rows().map((r) => r.fingerprint)).size),
			tokens: () => [
				...new Set(selection.rows().map((r) => excludeToken('fingerprint', r.fingerprint)))
			]
		},
		{
			label: hideLabel([...new Set(selection.rows().map((r) => r.host))], 'web assets'),
			tokens: () => [...new Set(selection.rows().map((r) => excludeToken('host', r.host)))]
		}
	]);

	function onQuery(value: string) {
		search = value;
		pageIndex = 0;
		syncUrl();
		schedule();
	}

	function drillGroup(query: string) {
		groupBy = '';
		onQuery(appendToken(search, query));
	}

	function onToken(token: string) {
		onQuery(appendToken(search, token));
	}

	function setStateTab(key: string) {
		onQuery(withTab(search, 'state', key));
	}

	let toolbarSignals = $derived.by((): SignalSpec[] =>
		QUICK_FILTERS.map((f) => ({
			key: f.token,
			label: f.label,
			token: f.token,
			on: holdsClause(search, f.token),
			onToggle: () =>
				onQuery(
					holdsClause(search, f.token)
						? withoutToken(search, f.token)
						: appendToken(search, f.token)
				)
		}))
	);
	let examples = $derived(
		secretQuerySchema.schema.examples.filter((e) => !QUICK_FILTERS.some((f) => f.token === e.query))
	);
	const leadSuggestions = createSuggestions({
		leads: () => examples,
		search: () => search,
		onSearch: onQuery,
		overlapping: () =>
			overlaps(QUICK_FILTERS.map((f) => tokenRule(f.token, holdsClause(search, f.token)))),
		total: () => total,
		ready: () => ready && seen,
		scope: () => `${projectId}:${scanId}`,
		count: (queries) => secretsApi.counts(projectId, scanId, queries)
	});
	let toolbarExtras = $derived(leadSuggestions.applied);
	function clearFilters() {
		let next = leadSuggestions.cleared();
		for (const { token } of QUICK_FILTERS) next = withoutToken(next, token);
		onQuery(next);
	}

	function toggleCheck(id: string) {
		const row = items.find((r) => r.id === id);
		if (row) selection.toggle(row);
	}

	function toggleSelectAll() {
		selection.toggleAll(items);
	}

	function onSort(key: string) {
		sort = sort.key === key ? { key, dir: sort.dir === 1 ? -1 : 1 } : { key, dir: -1 };
		pageIndex = 0;
		syncUrl();
		void runSearch();
	}

	function onPage(next: number) {
		pageIndex = Math.max(0, Math.min(next, pageCount - 1));
		syncUrl();
		void runSearch();
	}

	async function openRow(row: SecretRead) {
		drawerOpen = true;
		detailFailed = false;
		selected = { ...row, context: null, sightings_shown: [], sightings_truncated: false };
		try {
			const detail = await secretsApi.detail(projectId, scanId, row.id);
			if (selected?.id === row.id) selected = detail;
		} catch {
			if (selected?.id === row.id) detailFailed = true;
		}
	}

	function step(dir: -1 | 1) {
		const next = selectedIndex + dir;
		if (next >= 0 && next < items.length) {
			void openRow(items[next]);
		} else if (dir === 1 && pageIndex < pageCount - 1) {
			pendingSelect = 'first';
			onPage(pageIndex + 1);
		} else if (dir === -1 && pageIndex > 0) {
			pendingSelect = 'last';
			onPage(pageIndex - 1);
		}
	}

	const rows = new RowCursor('data-secret-row-index');
	$effect(() => {
		if (drawerOpen) rows.follow(selectedIndex);
	});
	let shortcutsOpen = $state(false);
	const SHORTCUTS: Shortcut[] = [
		['j / k', `Move between ${SEC.nounPlural}, also in the open sheet`],
		['Enter', `Open the ${SEC.noun}`],
		['/', 'Search'],
		['Esc', 'Clear the highlight']
	];

	function onKey(e: KeyboardEvent) {
		if (!active || e.metaKey || e.ctrlKey || e.altKey) return;
		if (keyTaken(e.target) || drawerOpen || topLayer() || inPopover(e.target)) return;
		if (e.key === '?') {
			e.preventDefault();
			shortcutsOpen = true;
			return;
		}
		if (groupBy || loading || errored || !items.length) return;
		if (e.key === 'Enter' && onControl(e.target, '[data-secret-row-index]')) return;
		rows.keys(e, items.length, (i) => void openRow(items[i]));
	}
</script>

<svelte:window onkeydown={onKey} />

<div
	class="z-20 bg-background md:sticky md:top-[var(--scan-tabs-h,0px)] md:pt-2"
	bind:clientHeight={barH}
>
	<QueryBar
		bind:this={queryBar}
		store={secretQuerySchema}
		recentsKey={SURFACE[SurfaceDimension.SECRETS].recentsKey}
		hint="group:cloud and is:exposed"
		value={search}
		facets={barFacets}
		onChange={onQuery}
		busy={refreshing}
		total={errored ? null : total}
		capped={totalCapped}
		serverError={queryError}
		onReady={(value) => (queryReady = value)}
		{active}
	/>
</div>

<Card.Root class="gap-0 overflow-clip rounded-t-none border-t-0 py-0">
	<div class="border-b px-2">
		<CountTabs
			tabs={STATE_TABS}
			value={stateTab}
			counts={stateCounts}
			capped={tabSearch ? tabCounts.capped : null}
			onChange={setStateTab}
		/>
	</div>

	{#if sideFailed}
		<div class="flex items-center gap-2 border-b px-4 py-2 text-xs">
			<TriangleAlert class="size-3.5 shrink-0 text-warning" />
			<span>Coverage not loaded</span>
			<Button variant="ghost" size="sm" class="ml-auto h-7" onclick={() => void loadSide()}>
				Retry
			</Button>
		</div>
	{:else}
		<CoverageStrip {coverage} {projectWide} />
	{/if}

	<FilterToolbar
		facets={[]}
		signals={toolbarSignals}
		extras={toolbarExtras}
		suggestions={leadSuggestions.list}
		onSuggest={leadSuggestions.apply}
		onClear={clearFilters}
	>
		{#snippet tools()}
			<ViewControls
				dimension={SurfaceDimension.SECRETS}
				dimensions={groupDimensions}
				{groupBy}
				onGroupBy={(key) => (groupBy = key)}
				sorts={SECRET_SORTS}
				sortKey={sort.key}
				sortDir={sort.dir}
				{onSort}
				columns={[]}
				visible={[]}
				onToggleColumn={() => {}}
				density="cozy"
				onDensity={() => {}}
				showColumns={false}
				{refreshing}
				onRefresh={() => {
					void runSearch();
					void loadSide();
					void loadGroups();
				}}
				{projectId}
				{scanId}
				{exportFilters}
				onShortcuts={() => (shortcutsOpen = true)}
			/>
		{/snippet}
	</FilterToolbar>

	<div class="@container/secrets">
		{#if groupBy}
			<GroupList
				set={groupSet}
				failed={groupFailed}
				onRetry={loadGroups}
				dimensions={groupDimensions}
				noun={SEC.noun}
				nounPlural={SEC.nounPlural}
				loading={groupLoading}
				onPick={drillGroup}
			/>
		{:else if loading}
			<TableSkeleton lead={secretSkeletonColumns(projectWide)} actions={false} selectable />
		{:else if errored}
			<EmptyState
				bare
				icon={TriangleAlert}
				title="Secrets not loaded"
				description={loadError ?? undefined}
			>
				<Button variant="outline" size="sm" onclick={() => void runSearch()}>Retry</Button>
			</EmptyState>
		{:else if items.length === 0 && !filtered && !projectWide && coverage && !coverage.ran}
			<EmptyState bare icon={KeyRound} title="Not scanned" />
		{:else if items.length === 0}
			<EmptyState
				bare
				icon={filtered ? SearchX : ShieldCheck}
				title={filtered ? 'No secrets match' : 'No secrets found'}
			>
				{#if filtered}
					<Button variant="outline" size="sm" onclick={() => onQuery('')}>
						<X class="h-4 w-4" /> Clear filters
					</Button>
				{/if}
			</EmptyState>
		{:else}
			<div role="table" aria-label={SEC.nounPlural}>
				<SecretListHeader
					sticky
					top={barH}
					{projectWide}
					sortKey={sort.key}
					sortDir={sort.dir}
					{selectAllChecked}
					onSelectAll={toggleSelectAll}
					{onSort}
				/>
				<div
					class="divide-y divide-border/50 transition-opacity {refreshing ? 'opacity-60' : ''}"
					{@attach rows.track}
				>
					{#each items as row, i (row.id)}
						<SecretRow
							{row}
							index={i}
							focused={rows.index === i}
							{term}
							selected={selected?.id === row.id}
							checked={selection.has(row.id)}
							{projectWide}
							onCheck={toggleCheck}
							onOpen={openRow}
							onFilter={onToken}
						/>
					{/each}
				</div>
			</div>

			<ResultsPagination
				{total}
				page={pageIndex}
				{pageSize}
				capped={totalCapped}
				noun={SEC.noun}
				plural={SEC.nounPlural}
				{onPage}
				onPageSize={(size) => {
					pageSize = size;
					pageIndex = 0;
					void runSearch();
				}}
			/>
		{/if}
	</div>
</Card.Root>

<RowSelectionBar
	count={selection.size}
	dimension={SurfaceDimension.SECRETS}
	{projectId}
	{scanId}
	copy={[{ label: 'URLs', values: () => [...new Set(selection.rows().map((r) => r.url))] }]}
	hide={hideOptions}
	onHide={(tokens) => {
		onQuery(appendTokens(search, tokens));
		selection.clear();
	}}
	ids={() => selection.ids()}
	{exportFilters}
	onDeleted={() => {
		selection.clear();
		void runSearch();
		void loadSide();
	}}
	onClear={() => selection.clear()}
/>

<ShortcutsDialog bind:open={shortcutsOpen} shortcuts={SHORTCUTS} />

<SecretDetailSheet
	{scanId}
	row={selected}
	failed={detailFailed}
	onRetry={() => selected && void openRow(selected)}
	open={drawerOpen}
	index={selectedIndex}
	pageOffset={pageIndex * pageSize}
	{total}
	capped={totalCapped}
	onStep={step}
	onCloseAutoFocus={rows.restore}
	onOpenChange={(value) => {
		drawerOpen = value;
		if (!value) selected = null;
	}}
/>
