<script lang="ts" module>
	import { formatCount } from '$lib/utilities/numbers';
	export const QUEUE_PARAMS = ['state', 'host', 'q', 'page'] as const;
</script>

<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { browser } from '$app/environment';
	import { goto, replaceState } from '$app/navigation';
	import { page as route } from '$app/state';
	import { toast } from 'svelte-sonner';
	import SearchIcon from '@lucide/svelte/icons/search';
	import RadarIcon from '@lucide/svelte/icons/radar';
	import EyeOffIcon from '@lucide/svelte/icons/eye-off';
	import CopyIcon from '@lucide/svelte/icons/copy';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as InputGroup from '$lib/components/ui/input-group/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import { selectAllState } from '$lib/components/scans/results/table/columns';
	import FilterToolbar from '$lib/components/scans/results/table/filter-toolbar.svelte';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import type { FacetSpec } from '$lib/components/scans/results/table/filter-toolbar';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import SelectionActionBar from '$lib/components/selection-action-bar.svelte';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import { connectorsApi } from '$lib/api/connectors';
	import { connectors } from '$lib/stores/connectors.svelte';
	import ProxySend from '$lib/components/scans/results/endpoints/proxy-send.svelte';
	import {
		confirmSend,
		handoffToProxy,
		proxyName
	} from '$lib/components/scans/results/endpoints/proxy';
	import RequestRow from './request-row.svelte';
	import RequestSheet from './request-sheet.svelte';
	import { REQUEST_COLUMNS, REQUEST_LEAD_COLUMNS } from './columns';
	import { proxyTool } from '$lib/stores/proxy-tool.svelte';
	import {
		ACTION_KIND_LABELS,
		CONNECTOR_POLL_MS,
		LIVE_POLL_MS,
		NEW_ROW_MS,
		MAX_HANDOFF,
		type ActionKind,
		CANDIDATE_STATES,
		CANDIDATE_STATE_LABELS
	} from '$lib/config/connectors';
	import { ROUTES } from '$lib/config/routes';
	import { afterPause } from '$lib/utilities/debounce';
	import { pluralWord } from '$lib/utilities/strings';
	import type {
		Candidate,
		CandidateQuery,
		CandidateState,
		Connector,
		QueueView
	} from '$lib/types/connector';

	let {
		connector,
		projectId,
		view,
		live = false
	}: {
		connector: Connector;
		projectId: string;
		view: QueueView;
		live?: boolean;
	} = $props();

	const VIEW_QUERY: Record<QueueView, CandidateQuery> = {
		missed: { notice: 'unseen_by_scans' },
		flagged: { flagged: true },
		out_of_scope: { notice: 'out_of_scope' },
		all: {}
	};
	const VIEW_EMPTY: Record<QueueView, string> = {
		missed: 'No missed requests',
		flagged: 'No flagged requests',
		out_of_scope: 'No out-of-scope requests',
		all: 'No requests'
	};

	const PAGE_SIZE = 50;

	const landed = new URLSearchParams(browser ? location.search : route.url.search);
	const landedState = landed.get('state') ?? '';
	const landedPage = Number.parseInt(landed.get('page') ?? '', 10);

	let stateFilter = $state<string>(
		CANDIDATE_STATES.includes(landedState as CandidateState) ? landedState : ''
	);
	let host = $state<string>(landed.get('host') ?? '');
	let search = $state(landed.get('q') ?? '');
	let applied = $state(landed.get('q') ?? '');
	let confirming = $state<{ action: 'scan' | 'ignore'; ids: string[] } | null>(null);
	let openedId = $state<string | null>(null);
	let now = $state(Date.now());
	let pageNumber = $state(landedPage > 1 ? landedPage - 1 : 0);
	let shownView: QueueView | null = null;
	let picked = new SvelteSet<string>();
	const sending = new SvelteSet<string>();
	let scanning = $state(false);
	let acting = $state(false);

	const connectorId = $derived(connector.id);
	const page = $derived(connectors.queue);
	const rows = $derived(page?.rows ?? []);
	const hosts = $derived(page?.hosts ?? []);
	const filters = $derived<CandidateQuery>({
		...VIEW_QUERY[view],
		state: stateFilter || undefined,
		host: host || undefined,
		search: applied || undefined,
		page: pageNumber + 1
	});
	const count = $derived(confirming?.ids.length ?? 0);
	const noun = $derived(pluralWord(count, 'request'));
	const openedRow = $derived(rows.find((r) => r.id === openedId) ?? null);
	const sendLabel = $derived(
		`Send to ${proxyName(connector, connectors.catalog)} ${ACTION_KIND_LABELS[proxyTool.kind]}`
	);
	const implied = $derived(VIEW_QUERY[view].notice ?? null);
	const columns = $derived(
		host || hosts.length < 2 ? REQUEST_COLUMNS.filter((c) => c.key !== 'host') : REQUEST_COLUMNS
	);
	const facets = $derived<FacetSpec[]>([
		{
			key: 'host',
			label: 'Host',
			options: hosts.map((row) => ({ value: row.host, label: row.host, count: row.count })),
			selected: host ? [host] : [],
			mono: true,
			single: true,
			onChange: (next) => setHost(next[0] ?? '')
		},
		{
			key: 'state',
			label: 'State',
			options: CANDIDATE_STATES.map((s) => ({ value: s, label: CANDIDATE_STATE_LABELS[s] })),
			selected: stateFilter ? [stateFilter] : [],
			single: true,
			onChange: (next) => {
				stateFilter = next[0] ?? '';
				pageNumber = 0;
			}
		}
	]);

	function setHost(next: string) {
		host = next;
		pageNumber = 0;
	}

	function clearFilters() {
		host = '';
		stateFilter = '';
		search = '';
		applied = '';
		pageNumber = 0;
	}

	$effect(() => {
		const next = view;
		untrack(() => {
			if (shownView !== null && shownView !== next) pageNumber = 0;
			shownView = next;
		});
	});

	$effect(() => {
		const values: [string, string][] = [
			['state', stateFilter],
			['host', host],
			['q', search.trim()],
			['page', pageNumber > 0 ? String(pageNumber + 1) : '']
		];
		void route.url;
		if (!browser || !(view in VIEW_QUERY)) return;
		untrack(() => {
			const url = new URL(location.href);
			for (const [key, value] of values) {
				if (value) url.searchParams.set(key, value);
				else url.searchParams.delete(key);
			}
			if (url.search === location.search) return;
			try {
				replaceState(url, route.state);
			} catch {}
		});
	});

	$effect(() => {
		const next = search;
		return afterPause(() => {
			if (applied === next) return;
			applied = next;
			pageNumber = 0;
		});
	});

	$effect(() => {
		const id = connectorId;
		const query = filters;
		untrack(() => {
			picked.clear();
			void connectors.loadQueue(id, projectId, query);
		});
	});

	$effect(() => {
		const id = connectorId;
		const query = filters;
		const every = live ? LIVE_POLL_MS : CONNECTOR_POLL_MS;
		const timer = setInterval(() => {
			now = Date.now();
			if (document.hidden || picked.size) return;
			void connectors.loadQueue(id, projectId, query, true);
		}, every);
		return () => clearInterval(timer);
	});

	function toggle(id: string) {
		if (picked.has(id)) picked.delete(id);
		else picked.add(id);
	}

	const selectAll = $derived(
		selectAllState(rows.filter((r) => picked.has(r.id)).length, rows.length)
	);

	function toggleAll() {
		const all = picked.size === rows.length;
		picked.clear();
		if (!all) for (const row of rows) picked.add(row.id);
	}

	async function reload() {
		await connectors.loadQueue(connector.id, projectId, filters);
		await connectors.load(projectId, true);
	}

	async function scan(ids: string[]) {
		scanning = true;
		try {
			const runs = await connectorsApi.scan(connector.id, projectId, ids);
			confirming = null;
			openedId = null;
			picked.clear();
			await reload();
			if (runs.length === 1) void goto(ROUTES.scan(runs[0].id));
			else toast.success(`${runs.length} scans started`);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Scan not started');
		} finally {
			scanning = false;
		}
	}

	async function sendToProxy(_connectorId: string, kind: ActionKind) {
		const sent = await handoffToProxy({
			connectorId: connector.id,
			projectId,
			body: { kind, candidate_ids: [...picked].slice(0, MAX_HANDOFF) },
			connectors: [connector],
			catalog: connectors.catalog
		});
		if (sent) {
			picked.clear();
			await reload();
		}
		return sent;
	}

	async function copyPicked() {
		const urls = rows.filter((row) => picked.has(row.id)).map((row) => row.url);
		if (!urls.length) return;
		if (await writeClipboard(urls.join('\n')))
			toast.success(`${formatCount(urls.length)} URLs copied`);
		else toast.error('Clipboard not available');
	}

	async function sendOne(row: Candidate, kind: ActionKind) {
		return handoffToProxy({
			connectorId: connector.id,
			projectId,
			body: { kind, candidate_ids: [row.id] },
			connectors: [connector],
			catalog: connectors.catalog
		});
	}

	async function sendRow(row: Candidate) {
		if (sending.has(row.id)) return;
		if (!(await confirmSend(connector, connectors.catalog, proxyTool.kind))) return;
		if (sending.has(row.id)) return;
		sending.add(row.id);
		try {
			await sendOne(row, proxyTool.kind);
		} finally {
			sending.delete(row.id);
		}
	}

	function fresh(row: Candidate): boolean {
		return now - new Date(row.first_seen_at).getTime() < NEW_ROW_MS;
	}

	async function ignore(ids: string[]) {
		acting = true;
		try {
			await connectorsApi.setState(connector.id, projectId, ids, 'ignored');
			confirming = null;
			openedId = null;
			picked.clear();
			await reload();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Requests not ignored');
		} finally {
			acting = false;
		}
	}

	function endpointsLink(row: Candidate): string {
		const dir = row.path.slice(0, row.path.lastIndexOf('/') + 1) || '/';
		return ROUTES.surface('endpoints', { ep_host: row.host, ep_dir: dir });
	}
</script>

<FilterToolbar {facets} onClear={clearFilters}>
	{#snippet tools()}
		<InputGroup.Root class="h-8 w-40 sm:w-72">
			<InputGroup.Addon><SearchIcon /></InputGroup.Addon>
			<InputGroup.Input
				bind:value={search}
				placeholder="Filter by URL"
				aria-label="Filter by URL"
			/>
		</InputGroup.Root>
	{/snippet}
</FilterToolbar>

{#if connector.unassigned > 0 && connector.unassigned === connector.candidates}
	<p class="border-b px-4 py-2 text-xs text-muted-foreground">No target covers these requests.</p>
{/if}

{#if connectors.queueLoading && rows.length === 0}
	<div class="space-y-2 p-4">
		{#each Array(6) as _, i (i)}
			<Skeleton class="h-11 w-full" />
		{/each}
	</div>
{:else if connectors.queueError && rows.length === 0}
	<EmptyState
		bare
		icon={TriangleAlertIcon}
		title="Requests not loaded"
		description={connectors.queueError}
	>
		<Button
			variant="outline"
			size="sm"
			onclick={() => connectors.loadQueue(connector.id, projectId, filters)}
		>
			Retry
		</Button>
	</EmptyState>
{:else if rows.length === 0}
	<EmptyState bare icon={RadarIcon} title={VIEW_EMPTY[view]} />
{:else}
	<ScrollArea orientation="horizontal">
		<div role="table" aria-label="Requests">
			<ListHeader
				lead={REQUEST_LEAD_COLUMNS}
				{columns}
				selectAllChecked={selectAll}
				selectAllLabel="Select all"
				onSelectAll={toggleAll}
				sortKey=""
				sortDir={1}
				onSort={() => {}}
			/>
			{#each rows as row (row.id)}
				<RequestRow
					{row}
					{columns}
					{implied}
					fresh={fresh(row)}
					active={openedId === row.id}
					checked={picked.has(row.id)}
					sendLabel={!connector.paused && may(Feature.BURP) ? sendLabel : null}
					sending={sending.has(row.id)}
					endpointsHref={row.target_id ? endpointsLink(row) : null}
					onCheck={() => toggle(row.id)}
					onOpen={() => (openedId = row.id)}
					onSend={() => sendRow(row)}
					onHost={setHost}
				/>
			{/each}
		</div>
	</ScrollArea>
	<ResultsPagination
		total={page?.total ?? 0}
		page={pageNumber}
		pageSize={PAGE_SIZE}
		noun="request"
		onPage={(next) => (pageNumber = next)}
	/>
{/if}

<SelectionActionBar selectedCount={picked.size} noun="request" onClear={() => picked.clear()}>
	{#if may(Feature.SCANS)}
		<LoadingButton
			loading={scanning}
			variant="ghost"
			size="sm"
			class="font-medium"
			loadingLabel="Starting"
			onclick={() => (confirming = { action: 'scan', ids: [...picked] })}
		>
			<RadarIcon class="h-3.5 w-3.5 text-muted-foreground" />
			Scan {picked.size}
		</LoadingButton>
	{/if}
	{#if !connector.paused && may(Feature.BURP)}
		<ProxySend
			connectors={[connector]}
			catalog={connectors.catalog}
			count={Math.min(picked.size, MAX_HANDOFF)}
			variant="ghost"
			onSend={sendToProxy}
		/>
	{/if}
	<Button variant="ghost" size="sm" class="font-medium" onclick={copyPicked}>
		<CopyIcon class="h-3.5 w-3.5 text-muted-foreground" />
		Copy URLs
	</Button>
	{#if may(Feature.TRIAGE)}
		<Button
			variant="ghost"
			size="sm"
			class="font-medium"
			disabled={acting}
			onclick={() => (confirming = { action: 'ignore', ids: [...picked] })}
		>
			<EyeOffIcon class="h-3.5 w-3.5 text-muted-foreground" />
			Ignore
		</Button>
	{/if}
</SelectionActionBar>

<RequestSheet
	row={openedRow}
	{connector}
	onClose={() => (openedId = null)}
	onSend={(kind) => (openedRow ? sendOne(openedRow, kind) : null)}
	onScan={(row) => (confirming = { action: 'scan', ids: [row.id] })}
	onIgnore={(row) => (confirming = { action: 'ignore', ids: [row.id] })}
	endpointsHref={openedRow?.target_id ? endpointsLink(openedRow) : null}
/>

<ConfirmDialog
	open={confirming !== null}
	title={confirming?.action === 'scan' ? `Scan ${count} ${noun}` : `Ignore ${count} ${noun}`}
	description={confirming?.action === 'scan' ? 'One scan per target.' : undefined}
	confirmLabel={confirming?.action === 'scan' ? 'Start scan' : 'Ignore'}
	loadingLabel={confirming?.action === 'scan' ? 'Starting' : 'Ignoring'}
	loading={scanning || acting}
	onOpenChange={(v) => {
		if (!v) confirming = null;
	}}
	onConfirm={() => {
		if (!confirming) return;
		if (confirming.action === 'scan') void scan(confirming.ids);
		else void ignore(confirming.ids);
	}}
/>
