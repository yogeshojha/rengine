<script lang="ts">
	import Stat from '$lib/components/stat.svelte';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import { onMount, untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { browser } from '$app/environment';
	import { page as route } from '$app/state';
	import { replaceState } from '$app/navigation';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Download from '@lucide/svelte/icons/download';
	import FilePlus from '@lucide/svelte/icons/file-plus';
	import Plus from '@lucide/svelte/icons/plus';
	import SearchX from '@lucide/svelte/icons/search-x';
	import Search from '@lucide/svelte/icons/search';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Upload from '@lucide/svelte/icons/upload';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import * as InputGroup from '$lib/components/ui/input-group';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import Hint from '$lib/components/hint.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import SeverityBar from '$lib/components/scans/results/vulnerabilities/severity-bar.svelte';
	import SeverityMark from '$lib/components/scans/results/vulnerabilities/severity-mark.svelte';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import TemplateSheet from './template-sheet.svelte';
	import CheckRow from './check-row.svelte';
	import { CHECK_COLUMNS, CHECK_LEAD_COLUMNS } from './columns';
	import RefreshButton from '$lib/components/refresh-button.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import FilterToolbar from '$lib/components/scans/results/table/filter-toolbar.svelte';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import type { FacetSpec, SignalSpec } from '$lib/components/scans/results/table/filter-toolbar';
	import {
		fitColumns,
		selectAllState,
		trackWidth
	} from '$lib/components/scans/results/table/columns';
	import CallbackServerSheet from './callback-server-sheet.svelte';
	import { oastApi } from '$lib/api/oast';
	import { CALLBACK_PANEL, PANEL_PARAM } from '$lib/config/routes';
	import { CALLBACK_SERVER, OAST_MODE_LABELS, OastMode } from '$lib/config/oast';
	import type { OastRead } from '$lib/types/oast';
	import { vulnTemplatesApi } from '$lib/api/vulnerabilities';
	import { auth } from '$lib/stores/auth.svelte';
	import SelectionDeleteBar from '$lib/components/selection-delete-bar.svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { relativeTime } from '$lib/utilities/dates';
	import {
		MAX_TEMPLATE_UPLOAD,
		SEVERITY_LABELS,
		SEVERITY_ORDER,
		TEMPLATE_ORIGIN_LABELS,
		TemplateOrigin
	} from '$lib/config/vulnerabilities';
	import { emptyTemplateFilter } from '$lib/types/vuln-template';
	import type {
		TemplateFilter,
		TemplateLibraryStats,
		VulnTemplateRead
	} from '$lib/types/vuln-template';
	import { afterPause } from '$lib/utilities/debounce';

	let { active = true }: { active?: boolean } = $props();

	const PAGE_SIZE = 25;
	const ALL = 'all';

	interface Criteria {
		search: string;
		severity: string;
		origin: string;
		set: string;
		onlyNew: boolean;
		onlyCallback: boolean;
	}

	function markFrom(params: URLSearchParams): string | null {
		const value = params.get('new');
		return value && !Number.isNaN(Date.parse(value)) ? value : null;
	}

	function criteriaFrom(params: URLSearchParams): Criteria {
		const severity = params.get('severity') ?? ALL;
		const origin = params.get('origin') ?? ALL;
		return {
			search: params.get('q') ?? '',
			severity: SEVERITY_ORDER.includes(severity) ? severity : ALL,
			origin: Object.hasOwn(TEMPLATE_ORIGIN_LABELS, origin) ? origin : ALL,
			set: params.get('set') || ALL,
			onlyNew: markFrom(params) !== null,
			onlyCallback: params.get('callback') === '1'
		};
	}

	function criteriaFilter(c: Criteria) {
		return {
			q: c.search.trim() || null,
			severities: c.severity === ALL ? [] : [c.severity],
			origins: c.origin === ALL ? [] : [c.origin],
			sets: c.set === ALL ? [] : [c.set],
			callback: c.onlyCallback
		};
	}

	function criteriaKey(c: Criteria): string {
		return JSON.stringify({ ...criteriaFilter(c), onlyNew: c.onlyNew });
	}

	const landed = untrack(() => active)
		? new URLSearchParams(browser ? location.search : route.url.search)
		: new URLSearchParams();
	const landedCriteria = criteriaFrom(landed);
	const landedMark = markFrom(landed);
	const landedPage = Number.parseInt(landed.get('page') ?? '', 10);
	let appliedKey = criteriaKey(landedCriteria);

	const isAdmin = $derived(auth.user?.is_superuser ?? false);

	let stats = $state<TemplateLibraryStats | null>(null);
	let statsLoading = $state(true);
	let statsError = $state<string | null>(null);
	const unsynced = $derived(
		!statsLoading && !statsError && !!stats && !stats.ready && stats.total === 0
	);
	let items = $state<VulnTemplateRead[]>([]);
	let total = $state(0);
	let listLoading = $state(true);
	let listError = $state<string | null>(null);
	let syncing = $state(false);
	let uploading = $state(false);
	let removing = $state<VulnTemplateRead | null>(null);
	let deleting = $state(false);
	let viewing = $state<VulnTemplateRead | null>(null);
	let creating = $state(false);
	let fileInput = $state<HTMLInputElement | null>(null);
	let filter = $state<TemplateFilter>({
		...emptyTemplateFilter(),
		...criteriaFilter(landedCriteria),
		limit: PAGE_SIZE,
		offset: landedPage > 1 ? (landedPage - 1) * PAGE_SIZE : 0
	});
	let search = $state(landedCriteria.search);
	let severity = $state(landedCriteria.severity);
	let origin = $state(landedCriteria.origin);
	let set = $state(landedCriteria.set);
	let onlyNew = $state(landedCriteria.onlyNew);
	let onlyCallback = $state(landedCriteria.onlyCallback);
	let oast = $state<OastRead | null>(null);
	let oastFailed = $state(false);
	let callbackOpen = $state(false);
	let seenAt = $state<string | null>(landedMark);
	let reqId = 0;

	let newCount = $state(0);

	function isNew(template: VulnTemplateRead): boolean {
		return (
			seenAt !== null &&
			template.origin === TemplateOrigin.OFFICIAL &&
			Date.parse(template.created_at) > Date.parse(seenAt)
		);
	}

	let pageIndex = $derived(Math.floor(filter.offset / PAGE_SIZE));
	let sets = $derived(stats?.sets ?? []);
	let severityCounts = $derived(
		(stats?.by_severity ?? []).map((part) => ({
			severity: part.key,
			label: part.label,
			count: part.count
		}))
	);

	let marked = false;

	async function countSince(mark: string): Promise<number> {
		try {
			const page = await vulnTemplatesApi.search({
				...emptyTemplateFilter(),
				new_since: mark,
				limit: 1
			});
			return page.total;
		} catch {
			return 0;
		}
	}

	async function loadStats() {
		statsLoading = true;
		try {
			stats = await vulnTemplatesApi.stats();
			statsError = null;
			if (!marked) {
				marked = true;
				seenAt = landedMark ?? stats.seen_at;
				newCount = landedMark ? await countSince(landedMark) : stats.new;
				void vulnTemplatesApi.seen().catch(() => undefined);
			}
		} catch (e) {
			stats = null;
			statsError = e instanceof Error ? e.message : 'Request failed.';
		} finally {
			statsLoading = false;
		}
	}

	async function loadList() {
		const my = ++reqId;
		listLoading = true;
		try {
			const res = await vulnTemplatesApi.search(filter);
			if (my !== reqId) return;
			items = res.items;
			total = res.total;
			listError = null;
		} catch (e) {
			if (my === reqId) {
				items = [];
				total = 0;
				listError = e instanceof Error ? e.message : 'Request failed.';
			}
		} finally {
			if (my === reqId) listLoading = false;
		}
	}

	$effect(() => {
		untrack(() => {
			void loadStats();
		});
	});

	$effect(() => {
		void JSON.stringify(filter);
		return afterPause(loadList);
	});

	$effect(() => {
		const next: Criteria = { search, severity, origin, set, onlyNew, onlyCallback };
		const newSince = onlyNew ? seenAt : null;
		untrack(() => {
			const key = criteriaKey(next);
			const changed = key !== appliedKey;
			if (!changed && filter.new_since === newSince) return;
			appliedKey = key;
			filter = {
				...filter,
				...criteriaFilter(next),
				new_since: newSince,
				offset: changed ? 0 : filter.offset
			};
		});
	});

	$effect(() => {
		const values: [string, string][] = [
			['q', search.trim()],
			['severity', severity === ALL ? '' : severity],
			['set', set === ALL ? '' : set],
			['origin', origin === ALL ? '' : origin],
			['new', onlyNew && seenAt ? seenAt : ''],
			['callback', onlyCallback ? '1' : ''],
			['page', pageIndex > 0 ? String(pageIndex + 1) : '']
		];
		const shown = active;
		void route.url;
		if (!browser) return;
		untrack(() => {
			const url = new URL(location.href);
			for (const [key, value] of values) {
				if (shown && value) url.searchParams.set(key, value);
				else url.searchParams.delete(key);
			}
			if (url.search === location.search) return;
			try {
				replaceState(url, {});
			} catch {}
		});
	});

	const callbackState = $derived(
		!oast || oast.mode === OastMode.OFF ? 'off' : oast.reason ? 'blocked' : 'on'
	);
	const CALLBACK_DOT: Record<string, string> = {
		on: 'bg-success',
		blocked: 'bg-warning',
		off: 'bg-muted-foreground/40'
	};

	function loadOast() {
		oastFailed = false;
		void oastApi
			.get()
			.then((row) => (oast = row))
			.catch(() => {
				oast = null;
				oastFailed = true;
			});
	}

	onMount(() => {
		loadOast();
	});

	$effect(() => {
		if (route.url.searchParams.get(PANEL_PARAM) === CALLBACK_PANEL)
			untrack(() => (callbackOpen = true));
	});

	$effect(() => {
		if (callbackOpen) return;
		const params = untrack(() => new URLSearchParams(location.search));
		if (params.get(PANEL_PARAM) !== CALLBACK_PANEL) return;
		params.delete(PANEL_PARAM);
		const qs = params.toString();
		try {
			replaceState(qs ? `?${qs}` : location.pathname, {});
		} catch {}
	});

	async function sync() {
		syncing = true;
		try {
			const res = await vulnTemplatesApi.sync();
			if (res.started) toast.success('Library sync started', { description: res.message });
			else toast.error(res.message);
		} catch {
			toast.error('Library sync not started');
		} finally {
			syncing = false;
		}
	}

	async function upload(event: Event) {
		const input = event.target as HTMLInputElement;
		const chosen = [...(input.files ?? [])];
		if (chosen.length > MAX_TEMPLATE_UPLOAD) {
			toast.error(
				`${chosen.length} files selected. The limit is ${MAX_TEMPLATE_UPLOAD} per upload.`
			);
			input.value = '';
			return;
		}
		if (!chosen.length) return;
		uploading = true;
		try {
			const files = await Promise.all(
				chosen.map(async (file) => ({ filename: file.name, content: await file.text() }))
			);
			const res = await vulnTemplatesApi.upload(files);
			const accepted = res.accepted.length;
			if (accepted) {
				toast.success(
					`${plural(accepted, 'template')} added`,
					res.replaced
						? {
								description: `${plural(res.replaced, 'existing template')} replaced`
							}
						: undefined
				);
			}
			for (const rejection of res.rejected) {
				toast.error(`${rejection.filename} not added`, { description: rejection.reason });
			}
			await Promise.all([loadStats(), loadList()]);
		} catch {
			toast.error('Templates not uploaded');
		} finally {
			uploading = false;
			input.value = '';
		}
	}

	async function toggle(template: VulnTemplateRead, enabled: boolean) {
		try {
			const updated = await vulnTemplatesApi.update(template.id, enabled);
			items = items.map((t) => (t.id === updated.id ? updated : t));
		} catch {
			toast.error('Template not updated');
		}
	}

	const picked = new SvelteSet<string>();

	function toggleCheck(id: string) {
		if (picked.has(id)) picked.delete(id);
		else picked.add(id);
	}

	async function remove() {
		const target = removing;
		if (!target) return;
		deleting = true;
		try {
			await vulnTemplatesApi.remove(target.id);
			picked.delete(target.id);
			toast.success(`${target.name} deleted`);
			removing = null;
			await Promise.all([loadStats(), loadList()]);
		} catch {
			toast.error('Template not deleted');
		} finally {
			deleting = false;
		}
	}

	function page(next: number) {
		filter = { ...filter, offset: Math.max(0, next) * PAGE_SIZE };
	}

	let tableWidth = $state(0);
	const customIds = $derived(
		items.filter((t) => t.origin === TemplateOrigin.CUSTOM).map((t) => t.id)
	);
	const selectable = $derived(isAdmin && customIds.length > 0);
	const columns = $derived(fitColumns(CHECK_COLUMNS, tableWidth, CHECK_LEAD_COLUMNS, selectable));
	const selectAll = $derived(
		selectAllState(customIds.filter((id) => picked.has(id)).length, customIds.length)
	);

	function toggleAll() {
		const all = customIds.every((id) => picked.has(id));
		for (const id of customIds) {
			if (all) picked.delete(id);
			else picked.add(id);
		}
	}

	// library-wide counts hold only while nothing narrows the list
	const unfiltered = $derived(
		!search.trim() && severity === ALL && set === ALL && origin === ALL && !onlyNew && !onlyCallback
	);
	const severityCount = $derived(new Map((stats?.by_severity ?? []).map((p) => [p.key, p.count])));
	const originCount = $derived<Record<string, number | undefined>>({
		[TemplateOrigin.OFFICIAL]: stats?.official,
		[TemplateOrigin.CUSTOM]: stats?.custom
	});

	const facets = $derived<FacetSpec[]>([
		{
			key: 'severity',
			label: 'Severity',
			options: SEVERITY_ORDER.map((value) => ({
				value,
				label: SEVERITY_LABELS[value],
				count: unfiltered ? severityCount.get(value) : undefined
			})),
			selected: severity === ALL ? [] : [severity],
			single: true,
			onChange: (next) => (severity = next[0] ?? ALL)
		},
		{
			key: 'set',
			label: 'Template set',
			options: sets.map((spec) => ({
				value: spec.key,
				label: spec.label,
				count: unfiltered ? spec.count : undefined
			})),
			selected: set === ALL ? [] : [set],
			single: true,
			onChange: (next) => (set = next[0] ?? ALL)
		},
		{
			key: 'origin',
			label: 'Origin',
			options: Object.entries(TEMPLATE_ORIGIN_LABELS).map(([value, label]) => ({
				value,
				label,
				count: unfiltered ? originCount[value] : undefined
			})),
			selected: origin === ALL ? [] : [origin],
			single: true,
			onChange: (next) => (origin = next[0] ?? ALL)
		}
	]);

	const signals = $derived<SignalSpec[]>([
		...(newCount > 0 || onlyNew
			? [
					{
						key: 'new',
						label: 'New',
						on: onlyNew,
						count: unfiltered ? newCount : null,
						onToggle: () => (onlyNew = !onlyNew)
					}
				]
			: []),
		...((stats?.callback ?? 0) > 0 || onlyCallback
			? [
					{
						key: 'callback',
						label: 'Callback required',
						on: onlyCallback,
						count: unfiltered ? (stats?.callback ?? null) : null,
						onToggle: () => (onlyCallback = !onlyCallback)
					}
				]
			: [])
	]);

	function clearFilters() {
		search = '';
		severity = ALL;
		set = ALL;
		origin = ALL;
		onlyNew = false;
		onlyCallback = false;
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0" {@attach trackWidth((w) => (tableWidth = w))}>
	<Card.Header class="border-b px-4 py-5">
		<Card.Title>Nuclei templates</Card.Title>
		{#if stats?.last_synced_at}
			<Card.Description>Synced {relativeTime(stats.last_synced_at)}</Card.Description>
		{/if}
		<Card.Action class="flex flex-wrap items-center justify-end gap-2">
			<Button variant="outline" size="sm" onclick={() => (callbackOpen = true)}>
				<span class="size-2 shrink-0 rounded-full {CALLBACK_DOT[callbackState]}" aria-hidden="true"
				></span>
				{CALLBACK_SERVER}
				<span class="text-muted-foreground">
					{callbackState === 'on' && oast ? OAST_MODE_LABELS[oast.mode as OastMode] : 'Off'}
				</span>
			</Button>
			<input
				bind:this={fileInput}
				type="file"
				accept=".yaml,.yml"
				multiple
				class="hidden"
				onchange={upload}
			/>
			<Hint text={isAdmin ? null : 'Editable by administrators'}>
				{#snippet child(hintProps)}
					<span {...hintProps} class="inline-flex">
						<DropdownMenu.Root>
							<DropdownMenu.Trigger>
								{#snippet child({ props })}
									<LoadingButton
										{...props}
										variant="outline"
										size="sm"
										loading={uploading}
										loadingLabel="Uploading"
										disabled={!isAdmin}
									>
										<Plus class="size-4" /> Add template
										<ChevronDown class="size-3.5 text-muted-foreground" />
									</LoadingButton>
								{/snippet}
							</DropdownMenu.Trigger>
							<DropdownMenu.Content align="end">
								<DropdownMenu.Item onclick={() => (creating = true)}>
									<FilePlus class="size-4" /> New template
								</DropdownMenu.Item>
								<DropdownMenu.Item onclick={() => fileInput?.click()}>
									<Upload class="size-4" /> Upload templates
								</DropdownMenu.Item>
							</DropdownMenu.Content>
						</DropdownMenu.Root>
					</span>
				{/snippet}
			</Hint>
			{#if !unsynced}
				{@render syncButton()}
			{/if}
		</Card.Action>
	</Card.Header>

	{#if unsynced}
		<EmptyState bare icon={Download} title="No templates synced">
			{@render syncButton()}
		</EmptyState>
	{:else}
		<div class="border-b px-4 py-4">
			{#if statsLoading}
				<Skeleton class="h-12 w-full" />
			{:else if statsError}
				<div class="flex items-start gap-3">
					<TriangleAlert class="mt-0.5 size-4 shrink-0 text-destructive" />
					<div class="flex flex-col gap-0.5">
						<p class="text-sm font-medium">Library not loaded</p>
						<p class="text-xs text-muted-foreground">{statsError}</p>
					</div>
				</div>
			{:else if !stats?.ready}
				<div class="flex items-start gap-3">
					<TriangleAlert class="mt-0.5 size-4 shrink-0 text-warning" />
					<p class="text-sm font-medium">Library not synced</p>
				</div>
			{:else}
				<div class="flex flex-wrap items-start gap-x-10 gap-y-4">
					<Stat label="Templates" value={stats.total} />
					<Stat label={TEMPLATE_ORIGIN_LABELS.official} value={stats.official} />
					<Stat label={TEMPLATE_ORIGIN_LABELS.custom} value={stats.custom} />
					{#if stats.callback > 0}
						<Stat
							label="Callback required"
							value={stats.callback}
							pressed={onlyCallback}
							onclick={() => (onlyCallback = !onlyCallback)}
						/>
					{/if}
					<div class="flex min-w-64 flex-1 flex-col gap-2">
						<SeverityBar counts={severityCounts} height="h-1.5" />
						<div class="flex flex-wrap gap-x-4 gap-y-1">
							{#each stats.by_severity as part (part.key)}
								<span class="flex items-center gap-1.5 text-xs">
									<SeverityMark severity={part.key} showLabel={false} />
									<span class="text-muted-foreground">{part.label}</span>
									<span class="tabular-nums">{formatCount(part.count)}</span>
								</span>
							{/each}
						</div>
					</div>
				</div>
			{/if}
		</div>

		<FilterToolbar {facets} {signals} onClear={clearFilters}>
			{#snippet tools()}
				<InputGroup.Root class="h-8 w-40 sm:w-72">
					<InputGroup.Addon><Search /></InputGroup.Addon>
					<InputGroup.Input
						bind:value={search}
						placeholder="Search by name or template ID"
						aria-label="Search templates"
					/>
				</InputGroup.Root>
				<RefreshButton onclick={() => Promise.all([loadStats(), loadList()])} busy={listLoading} />
			{/snippet}
		</FilterToolbar>

		{#if listLoading && items.length === 0}
			<RowSkeleton rows={6} avatar={null} trailing="h-5 w-8 rounded-full" />
		{:else if listError}
			<EmptyState bare icon={TriangleAlert} title="Templates not loaded" description={listError}>
				<Button variant="outline" size="sm" onclick={() => void loadList()}>Retry</Button>
			</EmptyState>
		{:else if items.length === 0}
			<EmptyState bare icon={SearchX} title="No matching templates" />
		{:else}
			<ScrollArea orientation="horizontal">
				<div role="table" aria-label="Templates">
					<ListHeader
						lead={CHECK_LEAD_COLUMNS}
						{columns}
						sortKey=""
						sortDir={1}
						onSort={() => {}}
						selectAllChecked={selectAll}
						selectAllLabel="Select all custom templates on this page"
						onSelectAll={selectable ? toggleAll : undefined}
					/>
					{#each items as template (template.id)}
						<CheckRow
							{template}
							{columns}
							{selectable}
							checked={picked.has(template.id)}
							fresh={isNew(template)}
							active={viewing?.id === template.id}
							editable={isAdmin}
							onCheck={() => toggleCheck(template.id)}
							onOpen={() => (viewing = template)}
							onToggle={(value) => toggle(template, value)}
							onRemove={() => (removing = template)}
						/>
					{/each}
				</div>
			</ScrollArea>
		{/if}

		{#if total > PAGE_SIZE}
			<ResultsPagination
				{total}
				page={pageIndex}
				pageSize={PAGE_SIZE}
				noun="template"
				onPage={page}
			/>
		{/if}
	{/if}
</Card.Root>

{#snippet syncButton()}
	<Hint text={isAdmin ? null : 'Editable by administrators'}>
		{#snippet child(props)}
			<span {...props} class="inline-flex">
				<LoadingButton
					size="sm"
					loading={syncing}
					loadingLabel="Syncing"
					disabled={!isAdmin}
					onclick={sync}
				>
					<Download class="size-4" /> Sync library
				</LoadingButton>
			</span>
		{/snippet}
	</Hint>
{/snippet}

<TemplateSheet
	template={viewing}
	{creating}
	onOpenChange={(value) => {
		if (!value) {
			viewing = null;
			creating = false;
		}
	}}
	onSaved={() => {
		void loadStats();
		void loadList();
	}}
/>

<ConfirmDialog
	destructive
	open={!!removing}
	onOpenChange={(value) => {
		if (!value) removing = null;
	}}
	title="Delete template"
	description={`Template ${removing?.name ?? ''} and its file are removed.`}
	confirmLabel="Delete"
	loadingLabel="Deleting"
	loading={deleting}
	onConfirm={remove}
/>

<SelectionDeleteBar
	ids={[...picked]}
	noun="template"
	removes="files"
	remove={(id) => vulnTemplatesApi.remove(id)}
	onDone={async () => {
		picked.clear();
		await Promise.all([loadStats(), loadList()]);
	}}
	onClear={() => picked.clear()}
/>

<CallbackServerSheet
	bind:open={callbackOpen}
	settings={oast}
	failed={oastFailed}
	onRetry={loadOast}
	onSaved={(row) => (oast = row)}
/>
