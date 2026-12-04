<script lang="ts" module>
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
	import LockIcon from '@lucide/svelte/icons/lock';
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import ListTreeIcon from '@lucide/svelte/icons/list-tree';
	import CopyIcon from '@lucide/svelte/icons/copy';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as InputGroup from '$lib/components/ui/input-group/index.js';
	import * as Select from '$lib/components/ui/select/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Checkbox } from '$lib/components/ui/checkbox/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import * as Table from '$lib/components/ui/table/index.js';
	import { selectAllState } from '$lib/components/scans/results/table/columns';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import Hint from '$lib/components/hint.svelte';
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
	import RequestDialog from './request-dialog.svelte';
	import { proxyTool } from '$lib/stores/proxy-tool.svelte';
	import SendIcon from '@lucide/svelte/icons/send';
	import {
		ACTION_KIND_LABELS,
		CONNECTOR_POLL_MS,
		LIVE_POLL_MS,
		NEW_ROW_MS,
		MAX_HANDOFF,
		type ActionKind,
		CANDIDATE_STATES,
		CANDIDATE_STATE_LABELS,
		NOTICE_HELP,
		NOTICE_LABELS,
		SOURCE_TOOL_LABELS,
		noticeTone
	} from '$lib/config/connectors';
	import { ROUTES } from '$lib/config/routes';
	import { relativeTime } from '$lib/utilities/dates';
	import { afterPause } from '$lib/utilities/debounce';
	import { httpStatusTextClass } from '$lib/utilities/scan-correlation';
	import { plural, pluralWord } from '$lib/utilities/strings';
	import { externalHref } from '$lib/utilities/links';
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
	const PARAMS_SHOWN = 3;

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
			toast.success(`${urls.length.toLocaleString()} URLs copied`);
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

<div class="flex flex-wrap items-center gap-2 border-b px-4 py-3">
	<InputGroup.Root class="min-w-52 flex-1">
		<InputGroup.Addon><SearchIcon class="size-4" /></InputGroup.Addon>
		<InputGroup.Input bind:value={search} placeholder="Filter by URL" aria-label="Filter by URL" />
	</InputGroup.Root>
	{#if hosts.length > 1 || host}
		<Select.Root
			type="single"
			value={host}
			onValueChange={(v) => {
				host = v ?? '';
				pageNumber = 0;
			}}
		>
			<Select.Trigger class="w-64" aria-label="Host">
				{host || `All hosts · ${hosts.length}`}
			</Select.Trigger>
			<Select.Content>
				<Select.Item value="">All hosts</Select.Item>
				{#each hosts as row (row.host)}
					<Select.Item value={row.host}>{row.host} · {row.count}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
	{/if}
	<Select.Root
		type="single"
		value={stateFilter}
		onValueChange={(v) => {
			stateFilter = v ?? '';
			pageNumber = 0;
		}}
	>
		<Select.Trigger class="w-36" aria-label="State">
			{stateFilter ? CANDIDATE_STATE_LABELS[stateFilter as Candidate['state']] : 'Any state'}
		</Select.Trigger>
		<Select.Content>
			<Select.Item value="">Any state</Select.Item>
			{#each CANDIDATE_STATES as s (s)}
				<Select.Item value={s}>{CANDIDATE_STATE_LABELS[s]}</Select.Item>
			{/each}
		</Select.Content>
	</Select.Root>
	<span class="text-muted-foreground text-xs tabular-nums">
		{plural(page?.total ?? 0, 'request')}
	</span>
	{#if live}
		<span class="flex items-center gap-1.5 text-xs">
			<span class="bg-success size-1.5 rounded-full" aria-hidden="true"></span>
			Live
		</span>
	{/if}
</div>

{#if connector.unassigned > 0 && connector.unassigned === connector.candidates}
	<p class="text-muted-foreground border-b px-4 py-2 text-xs">No target covers these requests.</p>
{/if}

{#if connectors.queueLoading && rows.length === 0}
	<div class="space-y-2 p-4">
		{#each Array(6) as _, i (i)}
			<Skeleton class="h-11 w-full" />
		{/each}
	</div>
{:else if connectors.queueError && rows.length === 0}
	<EmptyState
		icon={TriangleAlertIcon}
		title="Requests not loaded"
		description={connectors.queueError}
		class="rounded-none border-0 bg-transparent py-16"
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
	<EmptyState
		icon={RadarIcon}
		title={VIEW_EMPTY[view]}
		class="rounded-none border-0 bg-transparent py-16"
	/>
{:else}
	<Table.Root class="min-w-[760px] table-fixed">
		<Table.Header>
			<Table.Row>
				<Table.Head class="w-10">
					<Checkbox
						checked={selectAll === true}
						indeterminate={selectAll === 'indeterminate'}
						onCheckedChange={toggleAll}
						aria-label="Select all"
					/>
				</Table.Head>
				<Table.Head class="w-16">Method</Table.Head>
				<Table.Head>Shape</Table.Head>
				<Table.Head class="w-32">Parameters</Table.Head>
				<Table.Head class="w-16 text-right">Status</Table.Head>
				<Table.Head class="w-12 text-right">Hits</Table.Head>
				<Table.Head class="w-20">Source</Table.Head>
				<Table.Head class="w-20 text-right">Seen</Table.Head>
				<Table.Head class="w-24"><span class="sr-only">Actions</span></Table.Head>
			</Table.Row>
		</Table.Header>
		<Table.Body>
			{#each rows as row (row.id)}
				<Table.Row data-state={picked.has(row.id) ? 'selected' : undefined}>
					<Table.Cell class="align-top">
						<span class="flex h-5 items-center">
							<Checkbox
								checked={picked.has(row.id)}
								onCheckedChange={() => toggle(row.id)}
								aria-label={row.url}
							/>
						</span>
					</Table.Cell>
					<Table.Cell
						class="text-muted-foreground align-top font-mono text-2xs leading-5 whitespace-nowrap"
					>
						{row.methods.join(' ') || 'GET'}
					</Table.Cell>
					<Table.Cell class="align-top whitespace-normal">
						<div class="flex min-w-0 items-center gap-1.5">
							{#if row.authenticated}
								<Hint text="Session present">
									{#snippet child(props)}
										<span {...props} class="flex h-5 shrink-0 items-center">
											<LockIcon class="text-muted-foreground size-3" />
										</span>
									{/snippet}
								</Hint>
							{/if}
							<button
								type="button"
								class="hover:text-primary min-w-0 text-left font-mono text-xs leading-5 wrap-anywhere focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
								onclick={() => (openedId = row.id)}
							>
								{row.path}
							</button>
							{#if fresh(row)}
								<span class="text-info shrink-0 text-2xs font-medium">New</span>
							{/if}
						</div>
						{#if row.notices.length > 0 || row.title || (!host && hosts.length > 1)}
							<div class="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-2">
								{#if !host && hosts.length > 1}
									<span class="text-muted-foreground min-w-0 font-mono text-2xs wrap-anywhere"
										>{row.host}</span
									>
								{/if}
								{#each row.notices as item (item)}
									<Hint text={NOTICE_HELP[item] ?? ''}>
										{#snippet child(props)}
											<span {...props} class="text-2xs whitespace-nowrap {noticeTone(item)}">
												{NOTICE_LABELS[item] ?? item}
											</span>
										{/snippet}
									</Hint>
								{/each}
								{#if row.title}
									<span class="text-muted-foreground/70 min-w-0 text-2xs wrap-anywhere"
										>{row.title}</span
									>
								{/if}
							</div>
						{/if}
					</Table.Cell>
					<Table.Cell class="align-top whitespace-normal">
						{#if row.param_count > 0}
							<Hint text={row.params.join(', ')}>
								{#snippet child(props)}
									<span {...props} class="block truncate font-mono text-2xs leading-5">
										{row.params.slice(0, PARAMS_SHOWN).join(' ')}{row.param_count > PARAMS_SHOWN
											? ` +${row.param_count - PARAMS_SHOWN}`
											: ''}
									</span>
								{/snippet}
							</Hint>
						{:else}
							<span class="text-muted-foreground/40 text-2xs leading-5">—</span>
						{/if}
					</Table.Cell>
					<Table.Cell
						class="text-right align-top font-mono text-xs leading-5 tabular-nums {httpStatusTextClass(
							row.status_code
						)}">{row.status_code ?? '—'}</Table.Cell
					>
					<Table.Cell
						class="text-muted-foreground text-right align-top text-2xs leading-5 tabular-nums"
						>{row.hits > 1 ? row.hits : ''}</Table.Cell
					>
					<Table.Cell class="text-muted-foreground align-top text-2xs leading-5"
						>{SOURCE_TOOL_LABELS[row.source_tool] ?? row.source_tool}</Table.Cell
					>
					<Table.Cell
						class="text-muted-foreground text-right align-top text-2xs leading-5 whitespace-nowrap"
						>{relativeTime(row.last_seen_at)}</Table.Cell
					>
					<Table.Cell class="px-2 py-1.5 align-top">
						<span class="flex h-7 items-center justify-end gap-0.5">
							{#if !connector.paused && may(Feature.BURP)}
								<Hint text={sendLabel}>
									{#snippet child(props)}
										<Button
											{...props}
											variant="ghost"
											size="icon"
											class="size-7"
											aria-label={sendLabel}
											disabled={sending.has(row.id)}
											onclick={() => sendRow(row)}
										>
											<SendIcon class="size-3.5" />
										</Button>
									{/snippet}
								</Hint>
							{/if}
							{#if row.target_id}
								<Hint text="Open in Endpoints">
									{#snippet child(props)}
										<Button
											{...props}
											variant="ghost"
											size="icon"
											class="size-7"
											aria-label="Open in Endpoints"
											href={endpointsLink(row)}
										>
											<ListTreeIcon class="size-3.5" />
										</Button>
									{/snippet}
								</Hint>
							{/if}
							<Hint text="Open in a new tab">
								{#snippet child(props)}
									<Button
										{...props}
										variant="ghost"
										size="icon"
										class="size-7"
										aria-label="Open in a new tab"
										href={externalHref(row.url)}
										target="_blank"
										rel="noopener noreferrer"
									>
										<ExternalLinkIcon class="size-3.5" />
									</Button>
								{/snippet}
							</Hint>
						</span>
					</Table.Cell>
				</Table.Row>
			{/each}
		</Table.Body>
	</Table.Root>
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

<RequestDialog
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
