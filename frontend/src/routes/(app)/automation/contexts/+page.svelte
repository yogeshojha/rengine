<script lang="ts">
	import RefreshButton from '$lib/components/refresh-button.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { plural } from '$lib/utilities/strings';
	import { pageTitle } from '$lib/utilities/page-title';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { goto } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import Plus from '@lucide/svelte/icons/plus';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import ListChecks from '@lucide/svelte/icons/list-checks';
	import Search from '@lucide/svelte/icons/search';
	import ArrowUpDown from '@lucide/svelte/icons/arrow-up-down';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import SearchX from '@lucide/svelte/icons/search-x';

	import { scanContextsApi } from '$lib/api/scan-contexts';
	import { scanContextsStore } from '$lib/stores/scan-contexts.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { proxiesStore } from '$lib/stores/proxies.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { ROUTES, routeLabels } from '$lib/config/routes';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as InputGroup from '$lib/components/ui/input-group';
	import * as Select from '$lib/components/ui/select';
	import EmptyState from '$lib/components/empty-state.svelte';
	import PanelHead from '$lib/components/panel-head.svelte';
	import * as Card from '$lib/components/ui/card';
	import PageHeader from '$lib/components/page-header.svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import {
		fitColumns,
		selectAllState,
		trackWidth
	} from '$lib/components/scans/results/table/columns';
	import ContextRow from '$lib/components/contexts/context-row.svelte';
	import { CONTEXT_COLUMNS, CONTEXT_LEAD_COLUMNS } from '$lib/components/contexts/columns';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import SelectionDeleteBar from '$lib/components/selection-delete-bar.svelte';
	import { contextFacets } from '$lib/components/contexts/context-summary';
	import { CONTEXT_TEMPLATES, templateFacet } from '$lib/components/contexts/context-templates';
	import type { ScanContextRead } from '$lib/types/scan-context';

	type SortKey = 'recent' | 'name' | 'usage';
	const SORT_LABELS: Record<SortKey, string> = {
		recent: 'Recently used',
		name: 'Name',
		usage: 'Most used'
	};

	let isRefreshing = $state(false);
	let showLaunch = $state(false);
	let launchContextId = $state('');
	let contextToDelete = $state<ScanContextRead | null>(null);
	let showDeleteDialog = $state(false);
	let isDeleting = $state(false);
	const selectedIds = new SvelteSet<string>();
	const setup = $derived(may(Feature.SCAN_SETUP));
	let query = $state('');
	let sortKey = $state<SortKey>('recent');

	$effect(() => {
		const project = projectsStore.activeProject;
		const hasFetched = projectsStore.hasFetched;
		if (project && hasFetched) {
			untrack(() => {
				if (scanContextsStore.fetchedProjectId !== project.id) {
					selectedIds.clear();
					scanContextsStore.fetchContexts(project.id);
				}
			});
		}
	});

	$effect(() => {
		if (auth.user?.is_superuser && !proxiesStore.hasFetched) untrack(() => proxiesStore.fetch());
	});

	function proxyName(context: ScanContextRead): string | null {
		if (!context.proxy_id) return null;
		return proxiesStore.proxies.find((p) => p.id === context.proxy_id)?.name ?? null;
	}

	function lastUsed(context: ScanContextRead): number {
		return context.last_used_at ? Date.parse(context.last_used_at) : 0;
	}

	function compare(a: ScanContextRead, b: ScanContextRead): number {
		if (sortKey === 'name') return a.name.localeCompare(b.name);
		if (sortKey === 'usage') {
			return (b.usage?.scans ?? 0) - (a.usage?.scans ?? 0) || a.name.localeCompare(b.name);
		}
		return (
			lastUsed(b) - lastUsed(a) ||
			Date.parse(b.updated_at) - Date.parse(a.updated_at) ||
			a.name.localeCompare(b.name)
		);
	}

	const visibleContexts = $derived.by(() => {
		const term = query.trim().toLowerCase();
		const list = scanContextsStore.contexts.filter((context) => {
			if (!term) return true;
			if (context.name.toLowerCase().includes(term)) return true;
			if ((context.description ?? '').toLowerCase().includes(term)) return true;
			return contextFacets(context, proxyName(context)).some(
				(f) => f.set && f.value.toLowerCase().includes(term)
			);
		});
		return list.sort(compare);
	});

	function handleNewContext(template?: string) {
		const project = projectsStore.activeProject;
		if (!project) {
			toast.error('No project selected');
			return;
		}
		goto(ROUTES.newContext(template));
	}

	async function handleDuplicate(context: ScanContextRead) {
		const project = projectsStore.activeProject;
		if (!project || !context.id) return;
		const dup = await scanContextsStore.duplicateContext(context.id, project.id);
		if (dup) toast.success('Context duplicated');
		else toast.error(scanContextsStore.error ?? 'Context not duplicated');
	}

	function toggleSelect(id: string) {
		if (selectedIds.has(id)) selectedIds.delete(id);
		else selectedIds.add(id);
	}

	function clearSelection() {
		selectedIds.clear();
	}

	function toggleSelectAll() {
		const all = scanContextsStore.contexts;
		if (selectedIds.size >= all.length) selectedIds.clear();
		else for (const c of all) selectedIds.add(c.id);
	}

	async function confirmDelete() {
		if (!contextToDelete?.id) return;
		isDeleting = true;
		try {
			const ok = await scanContextsStore.deleteContext(
				contextToDelete.id,
				contextToDelete.project_id
			);
			if (ok) {
				toast.success('Context deleted');
				selectedIds.delete(contextToDelete.id);
				showDeleteDialog = false;
				contextToDelete = null;
			} else {
				toast.error(scanContextsStore.error ?? 'Context not deleted');
			}
		} finally {
			isDeleting = false;
		}
	}

	async function handleRefresh() {
		const project = projectsStore.activeProject;
		if (!project) return;
		isRefreshing = true;
		try {
			await scanContextsStore.fetchContexts(project.id);
			if (scanContextsStore.error && loaded) toast.error(scanContextsStore.error);
		} finally {
			isRefreshing = false;
		}
	}

	const total = $derived(scanContextsStore.contexts.length);
	let tableWidth = $state(0);
	const columns = $derived(fitColumns(CONTEXT_COLUMNS, tableWidth, CONTEXT_LEAD_COLUMNS, setup));
	const selectAll = $derived(selectAllState(selectedIds.size, total));
	const loaded = $derived(
		Boolean(projectsStore.activeProject) &&
			scanContextsStore.fetchedProjectId === projectsStore.activeProject?.id
	);
	const loadFailed = $derived(
		!loaded && Boolean(scanContextsStore.error) && !scanContextsStore.isLoading
	);
</script>

<svelte:head><title>{pageTitle(routeLabels.contexts)}</title></svelte:head>

<div class="flex flex-col gap-6">
	<PageHeader
		title={routeLabels.contexts}
		description="Credentials, rate limits, scope rules and proxy settings for a scan"
	>
		{#snippet actions()}
			<RefreshButton onclick={handleRefresh} busy={isRefreshing} />
			<GrantedControl feature={Feature.SCAN_SETUP}>
				{#snippet children({ denied, props })}
					<Button {...props} size="sm" disabled={denied} onclick={() => handleNewContext()}>
						<Plus class="size-4" />
						New context
					</Button>
				{/snippet}
			</GrantedControl>
		{/snippet}
	</PageHeader>

	{#if loadFailed}
		<EmptyState
			icon={TriangleAlert}
			title="Scan contexts not loaded"
			description={scanContextsStore.error ?? undefined}
		>
			<Button variant="outline" size="sm" onclick={handleRefresh}>Retry</Button>
		</EmptyState>
	{:else if !loaded}
		<Card.Root class="gap-0 overflow-hidden py-0">
			<RowSkeleton rows={3} avatar={null} trailing="h-5 w-20 rounded-md" />
		</Card.Root>
	{:else if total === 0}
		<Card.Root class="gap-0 overflow-hidden py-0">
			<PanelHead title="No scan contexts" />
			<div class="grid gap-2 p-5 sm:grid-cols-2 xl:grid-cols-4">
				{#each CONTEXT_TEMPLATES as template (template.key)}
					{@const facet = templateFacet(template)}
					<button
						type="button"
						class="group flex flex-col gap-3 rounded-lg border p-3 text-left transition-colors hover:bg-muted/40 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
						onclick={() => handleNewContext(template.key)}
					>
						<span class="flex items-start justify-between gap-2">
							<span class="text-sm font-medium">{template.title}</span>
							<ArrowRight
								size={14}
								class="mt-0.5 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100"
							/>
						</span>
						{#if facet}
							<p class="mt-auto text-2xs leading-relaxed text-foreground">{facet}</p>
						{/if}
					</button>
				{/each}
			</div>
		</Card.Root>
	{:else}
		<Card.Root class="gap-0 overflow-hidden py-0" {@attach trackWidth((w) => (tableWidth = w))}>
			<div class="flex flex-wrap items-center gap-2 border-b px-3 py-2">
				<span class="px-1 text-xs text-muted-foreground tabular-nums">
					{#if query.trim()}
						{visibleContexts.length} of {plural(total, 'context')}
					{:else}
						{plural(total, 'context')}
					{/if}
				</span>
				<InputGroup.Root class="ml-auto h-8 w-40 sm:w-72">
					<InputGroup.Addon>
						<Search />
					</InputGroup.Addon>
					<InputGroup.Input
						bind:value={query}
						placeholder="Search by name, auth or scope"
						aria-label="Search contexts"
					/>
				</InputGroup.Root>
				<Select.Root
					type="single"
					value={sortKey}
					onValueChange={(v) => v && (sortKey = v as SortKey)}
				>
					<Select.Trigger
						size="sm"
						class="w-[170px] gap-2 text-sm"
						aria-label="Sort contexts by {SORT_LABELS[sortKey]}"
					>
						<ArrowUpDown size={14} class="text-muted-foreground" />
						{SORT_LABELS[sortKey]}
					</Select.Trigger>
					<Select.Content>
						{#each Object.entries(SORT_LABELS) as [key, label] (key)}
							<Select.Item value={key} {label}>{label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</div>

			{#if visibleContexts.length === 0}
				<EmptyState bare icon={SearchX} title="No contexts match" compact>
					<Button variant="outline" size="sm" onclick={() => (query = '')}>Clear search</Button>
				</EmptyState>
			{:else}
				<ScrollArea orientation="horizontal">
					<div role="table" aria-label="Scan contexts">
						<ListHeader
							lead={CONTEXT_LEAD_COLUMNS}
							{columns}
							selectAllChecked={selectAll}
							selectAllLabel="Select every context"
							onSelectAll={setup ? toggleSelectAll : undefined}
							{sortKey}
							sortDir={sortKey === 'name' ? 1 : -1}
							onSort={(key) => (sortKey = key as SortKey)}
						/>
						{#each visibleContexts as context (context.id)}
							<ContextRow
								{context}
								{columns}
								proxyName={proxyName(context)}
								selectable={setup}
								checked={selectedIds.has(context.id)}
								onCheck={() => toggleSelect(context.id)}
								onEdit={() => goto(ROUTES.context(context.id))}
								onRun={() => {
									launchContextId = context.id;
									showLaunch = true;
								}}
								onDuplicate={() => handleDuplicate(context)}
								onDelete={() => {
									contextToDelete = context;
									showDeleteDialog = true;
								}}
							/>
						{/each}
					</div>
				</ScrollArea>
			{/if}
		</Card.Root>
	{/if}
</div>

{#if setup}
	<SelectionDeleteBar
		ids={[...selectedIds]}
		noun="context"
		remove={(id) => scanContextsApi.remove(id, projectsStore.activeProject?.id ?? '')}
		onDone={() => {
			selectedIds.clear();
			const project = projectsStore.activeProject;
			if (project) void scanContextsStore.fetchContexts(project.id);
		}}
		onClear={clearSelection}
	>
		<Button variant="ghost" size="sm" class="font-medium" onclick={toggleSelectAll}>
			<ListChecks class="h-3.5 w-3.5 text-muted-foreground" />
			{selectedIds.size >= total ? 'Deselect all' : 'Select all'}
		</Button>
	</SelectionDeleteBar>
{/if}

<ConfirmDialog
	destructive
	confirmLabel="Delete"
	loadingLabel="Deleting"
	bind:open={showDeleteDialog}
	title="Delete context"
	description={`Context ${contextToDelete?.name ?? ''} is removed.`}
	loading={isDeleting}
	onOpenChange={(open) => {
		showDeleteDialog = open;
		if (!open) contextToDelete = null;
	}}
	onConfirm={confirmDelete}
/>

<LaunchDialog bind:open={showLaunch} presetContextId={launchContextId} />
