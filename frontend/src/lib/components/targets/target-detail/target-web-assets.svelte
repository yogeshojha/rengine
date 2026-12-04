<script lang="ts">
	import { untrack } from 'svelte';
	import Search from '@lucide/svelte/icons/search';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import SearchX from '@lucide/svelte/icons/search-x';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Globe from '@lucide/svelte/icons/globe';
	import X from '@lucide/svelte/icons/x';
	import * as Card from '$lib/components/ui/card';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import ExportMenu from '$lib/components/scans/results/export-menu.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as InputGroup from '$lib/components/ui/input-group';
	import { Toggle } from '$lib/components/ui/toggle';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import Hint from '$lib/components/hint.svelte';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import { fitColumns, trackWidth } from '$lib/components/scans/results/table/columns';
	import SortMenu from '$lib/components/scans/results/table/sort-menu.svelte';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import AssetRow from './web-assets/asset-row.svelte';
	import { ASSET_COLUMNS, ASSET_LEAD_COLUMNS } from './web-assets/columns';
	import { targetsApi } from '$lib/api/targets';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import type { AssetSort, AssetState, TargetAssetPage } from '$lib/types/target-asset';
	import { ASSET_SORTS } from '$lib/types/target-asset';

	interface Props {
		targetId: string;
		onScan: () => void;
	}

	let { targetId, onScan }: Props = $props();

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const PAGE_SIZE = 50;
	const EMPTY = 'rounded-none border-0 bg-transparent py-16';

	let page = $state<TargetAssetPage | null>(null);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let search = $state('');
	let debounced = $state('');
	let assetState = $state<AssetState>('all');
	let live = $state(false);
	let sort = $state<AssetSort>('name');
	let order = $state<'asc' | 'desc'>('asc');
	let pageIndex = $state(0);
	let debounce: ReturnType<typeof setTimeout> | undefined;

	let tableWidth = $state(0);
	let columns = $derived(fitColumns(ASSET_COLUMNS, tableWidth, ASSET_LEAD_COLUMNS, false));
	let facets = $derived(page?.facets ?? null);
	let rows = $derived(page?.items ?? []);
	let tabs = $derived.by(() => {
		const out = [{ key: 'all', label: 'All' }];
		if (facets && facets.total > 0 && !facets.baseline) {
			out.push({ key: 'current', label: 'Current' });
			if (facets.new > 0) out.push({ key: 'new', label: 'New' });
			if (facets.gone > 0) out.push({ key: 'gone', label: 'Gone' });
		}
		return out;
	});
	let counts = $derived(
		facets
			? { all: facets.total, current: facets.current, new: facets.new, gone: facets.gone }
			: null
	);
	let filtered = $derived(debounced.trim() !== '' || assetState !== 'all' || live);

	$effect(() => {
		const value = search;
		clearTimeout(debounce);
		debounce = setTimeout(() => {
			debounced = value;
			pageIndex = 0;
		}, SEARCH_DEBOUNCE_MS);
		return () => clearTimeout(debounce);
	});

	$effect(() => {
		const project = projectsStore.activeProject;
		const query = { targetId, project, debounced, assetState, live, sort, order, pageIndex };
		if (!project || !targetId) return;
		untrack(() => load(query.project!.id));
	});

	let seq = 0;
	async function load(projectId: string) {
		const mine = ++seq;
		loading = true;
		try {
			const next = await targetsApi.searchAssets(targetId, projectId, {
				search: debounced.trim() || null,
				state: assetState,
				live,
				sort,
				order,
				limit: PAGE_SIZE,
				offset: pageIndex * PAGE_SIZE
			});
			if (mine !== seq) return;
			page = next;
			error = null;
		} catch (e) {
			if (mine !== seq) return;
			error = e instanceof Error ? e.message : 'Web assets not loaded';
		} finally {
			if (mine === seq) loading = false;
		}
	}

	function setSort(key: string) {
		if (sort === key) order = order === 'asc' ? 'desc' : 'asc';
		else {
			sort = key as AssetSort;
			order = key === 'name' ? 'asc' : 'desc';
		}
		pageIndex = 0;
	}

	function retry() {
		if (projectsStore.activeProject) load(projectsStore.activeProject.id);
	}

	function reset() {
		search = '';
		debounced = '';
		assetState = 'all';
		live = false;
		pageIndex = 0;
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0" {@attach trackWidth((w) => (tableWidth = w))}>
	<div class="border-b px-2">
		<CountTabs
			{tabs}
			value={assetState}
			{counts}
			onChange={(key) => {
				assetState = key as AssetState;
				pageIndex = 0;
			}}
		/>
	</div>

	<div class="flex flex-wrap items-center gap-2 border-b px-4 py-3">
		<InputGroup.Root class="w-auto min-w-[min(100%,16rem)] flex-1">
			<InputGroup.Addon><Search /></InputGroup.Addon>
			<InputGroup.Input
				bind:value={search}
				placeholder="Search web asset, title or address"
				aria-label="Search web assets"
			/>
		</InputGroup.Root>
		<Hint text="Only assets that answered an HTTP request">
			{#snippet child(props)}
				<Toggle
					{...props}
					variant="outline"
					size="lg"
					pressed={live}
					onPressedChange={(v) => {
						live = v;
						pageIndex = 0;
					}}
					class="font-normal"
				>
					Responding
					{#if facets}
						<span class="ml-1.5 text-xs text-muted-foreground tabular-nums">
							{facets.live.toLocaleString()}
						</span>
					{/if}
				</Toggle>
			{/snippet}
		</Hint>
		<SortMenu
			sorts={[...ASSET_SORTS]}
			sortKey={sort}
			sortDir={order === 'asc' ? 1 : -1}
			onSort={setSort}
		/>
		{#if may(Feature.REPORTING)}
			<ExportMenu
				dimension={SurfaceDimension.WEB_ASSETS}
				projectId={projectsStore.activeProject?.id ?? ''}
				{targetId}
				filters={{}}
			/>
		{/if}
		<Button variant="outline" size="icon-sm" aria-label="Refresh" onclick={retry}>
			<RefreshCw class="size-4 {loading ? 'animate-spin' : ''}" />
		</Button>
	</div>

	{#if loading && !page}
		<ScrollArea orientation="horizontal">
			<TableSkeleton lead={ASSET_LEAD_COLUMNS} {columns} />
		</ScrollArea>
	{:else if error}
		<EmptyState
			class={EMPTY}
			icon={TriangleAlert}
			title="Web assets not loaded"
			description={error}
		>
			<Button size="sm" variant="outline" onclick={retry}>Retry</Button>
		</EmptyState>
	{:else if rows.length === 0 && filtered}
		<EmptyState class={EMPTY} icon={SearchX} title="No web assets match">
			<Button size="sm" variant="outline" onclick={reset}>
				<X class="size-4" /> Clear filters
			</Button>
		</EmptyState>
	{:else if rows.length === 0}
		<EmptyState class={EMPTY} icon={Globe} title="No web assets">
			<GrantedControl feature={Feature.SCANS}>
				{#snippet children({ denied, props })}
					<Button {...props} size="sm" disabled={denied} onclick={onScan}>Start scan</Button>
				{/snippet}
			</GrantedControl>
		</EmptyState>
	{:else}
		<ScrollArea orientation="horizontal">
			<div>
				<ListHeader
					lead={ASSET_LEAD_COLUMNS}
					{columns}
					sortKey={sort}
					sortDir={order === 'asc' ? 1 : -1}
					onSort={setSort}
				/>
				<div class="divide-y">
					{#each rows as asset (asset.name)}
						<AssetRow {asset} {columns} term={debounced.trim()} />
					{/each}
				</div>
			</div>
		</ScrollArea>
		<ResultsPagination
			total={page?.total ?? 0}
			page={pageIndex}
			pageSize={PAGE_SIZE}
			noun={WEB.noun}
			plural={WEB.nounPlural}
			onPage={(p) => (pageIndex = p)}
		/>
	{/if}
</Card.Root>
