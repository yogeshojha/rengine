<script lang="ts">
	import { SvelteSet } from 'svelte/reactivity';
	import Hint from '$lib/components/hint.svelte';
	import Info from '@lucide/svelte/icons/info';
	import { Input } from '$lib/components/ui/input';
	import ResultsPagination from '../table/results-pagination.svelte';
	import { plural, pluralWord } from '$lib/utilities/strings';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import * as Sheet from '$lib/components/ui/sheet';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import { ROUTES } from '$lib/config/routes';
	import { MAX_QUERY_LENGTH, type ResultTab } from '$lib/config/surface';
	import { FINDING_STATE_LABELS, FindingState } from '$lib/config/timeline';
	import { exactToken } from '$lib/utilities/scan-insights';
	import { originLabel, type ScanVulnerabilities } from '$lib/utilities/vulns';
	import { formatCount } from '$lib/utilities/numbers';
	import { formatShortDate } from '$lib/utilities/dates';
	import type { ScanRead } from '$lib/types/scan';
	import type { FindingLifespan, CheckRow } from '$lib/types/timeline';
	import { spreadOf, type Transitions } from './review';
	import SeverityMark from '../vulnerabilities/severity-mark.svelte';

	interface Props {
		flow: Transitions | null;
		dropped: { host: string; reason: string }[];
		vulns: ScanVulnerabilities | null;
		growing: CheckRow[];
		scan: ScanRead;
		onTab: (tab: ResultTab, filter?: string) => void;
		checksLimited: boolean;
	}
	let { flow, dropped, vulns, growing, scan, onTab, checksLimited }: Props = $props();
	let open = $state(false);
	let mode = $state<'outcomes' | 'coverage' | 'items'>('outcomes');
	let title = $state('');
	let list = $state.raw<FindingLifespan[]>([]);
	const selected = new SvelteSet<string>();
	const HOST_PAGE_SIZE = 25;
	const batchLabel = 'Max templates per batch';
	let page = $state(0);
	let search = $state('');
	let term = $derived(search.trim().toLowerCase());
	let matches = $derived(
		term ? dropped.filter((d) => d.host.toLowerCase().includes(term)) : dropped
	);
	let current = $derived(
		Math.min(page, Math.max(0, Math.ceil(matches.length / HOST_PAGE_SIZE) - 1))
	);
	let start = $derived(current * HOST_PAGE_SIZE);
	let query = $derived([...selected].map((host) => exactToken('host', host)).join(' or '));
	let outcomesList = $derived(
		flow
			? [
					{ title: 'Still present', items: flow.again, css: 'bg-muted-foreground' },
					{ title: 'Retested clean', items: flow.clean, css: 'bg-success' },
					{ title: 'Not retested', items: flow.untested, css: 'bg-warning' },
					{ title: 'Returned after a clean test', items: flow.returned, css: 'bg-sev-critical' }
				]
			: []
	);
	let shortfall = $derived.by(() => {
		const groups = vulns?.coverage.filter((c) => c.templates_selected != null) ?? [];
		if (!groups.length || groups.some((c) => c.templates_loaded == null)) return null;
		return groups.reduce((n, c) => n + Math.max(0, c.templates_selected! - c.templates_loaded!), 0);
	});
	let link = $derived(ROUTES.scanTab(scan.id, 'vulnerabilities', { vuln_view: 'timeline' }));
	export function inspect(name: string, items: FindingLifespan[]) {
		title = name;
		list = items;
		mode = 'items';
		open = true;
	}
	export function outcomes() {
		title = 'Retest results';
		mode = 'outcomes';
		open = true;
	}
	export function coverage() {
		title = 'Coverage gaps';
		mode = 'coverage';
		open = true;
	}
	function hosts(filter: string) {
		open = false;
		onTab('web-assets', filter);
	}
</script>

{#snippet outcomeRows()}
	{#each outcomesList as line (line.title)}
		<button
			class="flex w-full items-center gap-2.5 border-b py-3 text-left text-sm last:border-0 enabled:hover:text-primary"
			disabled={!line.items.length}
			onclick={() => inspect(line.title, line.items)}
		>
			<span class="size-2 rounded-full {line.css}"></span>
			{line.title}
			<b class="ml-auto font-medium tabular-nums">{formatCount(line.items.length)}</b>
			<ChevronRight class="size-3.5 text-muted-foreground" />
		</button>
	{/each}
{/snippet}
{#if flow || growing.length || vulns?.ran || dropped.length}
	<section class="grid gap-3" aria-label="Follow-up">
		<h2 class="text-lg font-semibold tracking-tight">Follow-up</h2>
		<div class="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,19rem),1fr))]">
			{#if flow}
				<Card.Root class="min-w-0 gap-0 py-0">
					<div class="flex-1 p-4 pb-1">
						<h3 class="font-semibold">Retest results</h3>
						<p class="mt-1 mb-2 text-xs text-muted-foreground">Compared with the preceding run</p>
						{@render outcomeRows()}
					</div>
					<Button variant="link" class="h-11 justify-start rounded-none border-t" onclick={outcomes}
						>Review outcomes <ChevronRight /></Button
					>
				</Card.Root>
			{/if}
			{#if growing.length}
				<Card.Root class="min-w-0 gap-0 py-0">
					<div class="flex-1 p-4 pb-1">
						<h3 class="font-semibold">Finding types affecting more assets</h3>
						<p class="mt-1 mb-2 text-xs text-muted-foreground">
							Affected hosts in two tested scans{checksLimited ? ' · selected finding types' : ''}
						</p>
						{#each growing.slice(0, 4) as c (c.template_id)}
							{@const change = spreadOf(c)}
							{#if change}
								<button
									class="flex w-full items-center gap-3 border-b py-3 text-left text-sm last:border-0 hover:text-primary"
									onclick={() => onTab('vulnerabilities', exactToken('template', c.template_id))}
								>
									<span class="flex-1 truncate" title={c.template_name}
										>{c.template_name || c.template_id}</span
									>
									<span class="flex h-5 items-end gap-0.5"
										>{#each c.cells as v, i (i)}<span
												class="w-1 rounded-t-sm bg-primary/40 last:bg-primary"
												style:height={(100 * v.hosts) / Math.max(1, c.peak) + '%'}
											></span>{/each}</span
									>
									<span class="flex items-center gap-1 text-xs tabular-nums"
										>{change.previous}
										<ArrowRight class="size-3 text-muted-foreground" />
										<b>{change.current}</b></span
									><ChevronRight class="size-3.5" />
								</button>
							{/if}
						{/each}
					</div>
					<Button
						variant="link"
						class="h-11 justify-start rounded-none border-t"
						href={ROUTES.scanTab(scan.id, 'vulnerabilities', {
							vuln_view: 'timeline',
							vuln_mode: 'checks'
						})}>All finding types <ChevronRight /></Button
					>
				</Card.Root>
			{/if}
			{#if vulns && (vulns.ran || dropped.length)}
				<Card.Root class="min-w-0 gap-0 py-0">
					<div class="flex-1 p-4 pb-2">
						<h3 class="font-semibold">Coverage gaps</h3>
						<p class="mt-1 text-xs text-muted-foreground">
							Vulnerability scan · {plural(vulns.scanned_hosts, 'scanned host')}
						</p>
						<p class="mt-3 text-sm">
							<b class="text-xl tabular-nums">{formatCount(vulns.targets_dropped)}</b>
							{pluralWord(vulns.targets_dropped, 'dropped target')}
						</p>
						{#each dropped.slice(0, 2) as d (d.host)}
							<button
								class="flex w-full items-center justify-between gap-2 border-b py-2 text-left last:border-0 hover:text-primary"
								onclick={coverage}
							>
								<span class="grid min-w-0"
									><span class="truncate font-mono text-xs">{d.host}</span><span
										class="truncate text-xs text-muted-foreground">{d.reason}</span
									></span
								><ChevronRight class="size-4 shrink-0" />
							</button>
						{:else}
							<p class="mt-3 text-sm text-muted-foreground">
								{shortfall
									? 'Templates not loaded · ' + formatCount(shortfall)
									: vulns.targets_dropped
										? 'Individual host details are unavailable.'
										: 'No dropped hosts reported.'}
							</p>
						{/each}
					</div>
					<Button variant="link" class="h-11 justify-start rounded-none border-t" onclick={coverage}
						>Inspect coverage <ChevronRight /></Button
					>
				</Card.Root>
			{/if}
		</div>
	</section>
{/if}
<Sheet.Root bind:open>
	<Sheet.Content size="lg" class="gap-0">
		<Sheet.Header class="border-b">
			<Sheet.Title>{title}</Sheet.Title>
			<Sheet.Description
				>{mode === 'coverage'
					? 'Results are unknown for skipped hosts.'
					: mode === 'items'
						? 'Evidence from the last scan that detected each finding.'
						: 'Retest results are independent of review status and ticket status.'}</Sheet.Description
			>
		</Sheet.Header>
		<div class="min-h-0 flex-1 overflow-y-auto p-5">
			{#if mode === 'outcomes'}
				{@render outcomeRows()}
			{:else if mode === 'items'}
				{#each list as life (life.finding.fingerprint)}
					{@const f = life.finding}
					<a
						class="flex items-center gap-3 border-b py-3 hover:text-primary"
						href={ROUTES.scanTab(f.scan_id, 'vulnerabilities', {
							vuln_view: 'findings',
							vuln: f.id
						})}
					>
						<SeverityMark severity={f.severity} showLabel={false} /><span
							class="grid min-w-0 grow gap-1"
						>
							<span class="truncate text-sm font-medium">{f.template_name || f.template_id}</span>
							<span class="truncate font-mono text-xs text-muted-foreground">{originLabel(f)}</span>
							<span class="text-xs text-muted-foreground"
								>{life.state === FindingState.FIXED
									? 'Retested clean'
									: FINDING_STATE_LABELS[life.state]} · last seen {formatShortDate(
									f.discovered_at
								)}</span
							>
						</span><ArrowUpRight class="size-4 shrink-0" />
					</a>
				{/each}
			{:else if vulns}
				{#each [['Hosts scanned', vulns.scanned_hosts], ['Targets dropped', vulns.targets_dropped], [batchLabel, vulns.templates_run], ['Templates not loaded', shortfall], ['Requests', vulns.requests_sent]] as [name, value] (name)}
					<div class="flex justify-between gap-4 border-b py-3 text-sm">
						{#if name === batchLabel}
							<Hint
								text="Highest template count in one batch, based on loaded templates or the selected count when unavailable."
							>
								{#snippet child(props)}
									<button
										{...props}
										type="button"
										class="inline-flex cursor-help items-center gap-1 text-left text-muted-foreground"
									>
										{batchLabel}
										<Info class="size-3.5 shrink-0" />
									</button>
								{/snippet}
							</Hint>
						{:else}
							<span class="text-muted-foreground">{name}</span>
						{/if}
						{typeof value === 'number' ? formatCount(value) : '—'}
					</div>
				{/each}
				{#if dropped.length}
					<h3 class="mt-6 text-sm font-semibold">
						{#if dropped.length < vulns.targets_dropped}
							Sample of {formatCount(dropped.length)} of {formatCount(vulns.targets_dropped)} dropped
							hosts
						{:else}
							Reported hosts · {formatCount(dropped.length)}
						{/if}
					</h3>
					{#if dropped.length > HOST_PAGE_SIZE}
						<Input
							class="mt-3 h-8"
							type="search"
							aria-label="Filter reported hosts"
							placeholder="Filter reported hosts"
							bind:value={search}
							oninput={() => (page = 0)}
						/>
					{/if}
					{#each matches.slice(start, start + HOST_PAGE_SIZE) as d (d.host)}
						<label class="flex cursor-pointer items-center gap-3 border-b py-3">
							<input
								type="checkbox"
								checked={selected.has(d.host)}
								onchange={(e) =>
									e.currentTarget.checked ? selected.add(d.host) : selected.delete(d.host)}
								value={d.host}
								class="size-4 shrink-0 accent-primary"
							/>
							<span class="grid min-w-0 gap-1"
								><span class="font-mono text-xs wrap-anywhere">{d.host}</span><span
									class="text-xs text-muted-foreground">{d.reason}</span
								></span
							>
						</label>
					{:else}<p class="py-4 text-sm text-muted-foreground">No matching hosts</p>
					{/each}
					{#if query.length > MAX_QUERY_LENGTH}<p class="mt-2 text-sm text-warning">
							Select fewer hosts to fit the search limit.
						</p>{/if}
				{/if}
			{/if}
		</div>
		{#if mode === 'coverage' && matches.length > HOST_PAGE_SIZE}
			<ResultsPagination
				noun="host"
				page={current}
				pageSize={HOST_PAGE_SIZE}
				total={matches.length}
				onPage={(n) => (page = n)}
			/>
		{/if}
		<Sheet.Footer class="flex-row flex-wrap justify-end border-t">
			{#if mode === 'coverage'}
				{#if dropped.length}
					{#if selected.size}<Button variant="ghost" onclick={() => selected.clear()}
							>Clear selection</Button
						>{/if}
					<Button
						disabled={!selected.size || query.length > MAX_QUERY_LENGTH}
						onclick={() => hosts(query)}>View web assets <ArrowRight /></Button
					>
				{:else}<Button
						onclick={() => {
							open = false;
							onTab('vulnerabilities');
						}}>View vulnerability results</Button
					>{/if}
			{:else}
				{#if mode === 'items'}<Button variant="outline" onclick={outcomes}>All outcomes</Button
					>{/if}
				<Button href={link}>Finding history <ArrowRight /></Button>
			{/if}
		</Sheet.Footer>
	</Sheet.Content>
</Sheet.Root>
