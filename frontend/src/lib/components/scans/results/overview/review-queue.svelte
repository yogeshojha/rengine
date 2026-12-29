<script lang="ts">
	import { plural } from '$lib/utilities/strings';
	import { SvelteSet } from 'svelte/reactivity';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import Repeat2 from '@lucide/svelte/icons/repeat-2';
	import Plus from '@lucide/svelte/icons/plus';
	import Clock from '@lucide/svelte/icons/clock';
	import ShieldAlert from '@lucide/svelte/icons/shield-alert';
	import Layers from '@lucide/svelte/icons/layers';
	import Waypoints from '@lucide/svelte/icons/waypoints';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import * as Sheet from '$lib/components/ui/sheet';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import TicketChip from '$lib/components/issue-trackers/ticket-chip.svelte';
	import { ROUTES } from '$lib/config/routes';
	import { FINDING_STATE_LABELS, FindingState } from '$lib/config/timeline';
	import { CoverageStatus, SEVERITY_CHIP, severityLabel } from '$lib/config/vulnerabilities';
	import { evidenceLabel } from '$lib/config/evidence';
	import { formatShortDate, formatDateTime } from '$lib/utilities/dates';
	import {
		originLabel,
		type ScanVulnerabilities,
		type VulnerabilityRead
	} from '$lib/utilities/vulns';
	import { exactToken } from '$lib/utilities/scan-insights';
	import type { TimelineScan } from '$lib/types/timeline';
	import type { ResultTab } from '$lib/config/surface';
	import { isPriority, NEW_TEMPLATE, PAGE_SIZE, type ReviewRow } from './review';

	interface Props {
		rows: ReviewRow[];
		scans: TimelineScan[];
		vulns: ScanVulnerabilities | null;
		loading: boolean;
		failed: boolean;
		limited: boolean;
		baseline: boolean;
		scanId: string;
		onTab: (tab: ResultTab, filter?: string) => void;
		onRetry: () => void;
	}
	let { rows, scans, vulns, loading, failed, limited, baseline, scanId, onTab, onRetry }: Props =
		$props();
	const reviewed = new SvelteSet<string>();
	const key = (row: ReviewRow) => row.finding.fingerprint;
	const seen = (row: ReviewRow) => reviewed.has(key(row));
	const label = (f: VulnerabilityRead) => f.template_name || f.template_id;
	const reasonIcons = {
		Returned: Repeat2,
		[NEW_TEMPLATE]: Layers,
		'First seen': Plus,
		'Wider impact': Waypoints,
		'Listed in KEV': ShieldAlert,
		'Seen again': Clock,
		Baseline: Layers,
		Observed: Clock
	};
	const marks: Record<FindingState, string> = {
		[FindingState.REGRESSED]: 'var(--sev-critical-ink)',
		[FindingState.OPEN]: 'var(--sev-high-ink)',
		[FindingState.FIXED]: 'var(--success)',
		[FindingState.NOT_TESTED]: 'var(--warning)',
		[FindingState.UNOBSERVED]: 'var(--muted-foreground)',
		[FindingState.UNSEEN]: 'var(--muted-foreground)'
	};
	const resultLabel = (s: FindingState) =>
		s === FindingState.FIXED ? 'Retested clean' : FINDING_STATE_LABELS[s];
	const tabs = ['Priority', 'New', 'Pending', 'Reviewed'] as const;
	type Filter = (typeof tabs)[number];
	let filter = $state<Filter | null>(null);
	let page = $state(0);
	let pending = $derived(rows.filter((r) => !seen(r)));
	let groups = $derived({
		Priority: pending.filter(isPriority),
		New: pending.filter((r) => (r.history?.is_new ?? r.finding.is_new) && r.reason !== 'Returned'),
		Pending: pending,
		Reviewed: rows.filter(seen)
	});
	let active = $derived(
		filter ??
			(groups.Priority.length
				? 'Priority'
				: pending.length
					? 'Pending'
					: groups.Reviewed.length
						? 'Reviewed'
						: 'Pending')
	);
	let items = $derived(groups[active]);
	let offset = $derived(
		Math.min(page, Math.max(0, Math.ceil(items.length / PAGE_SIZE) - 1)) * PAGE_SIZE
	);
	let hasRuns = $derived(scans.length > 1 && rows.some((r) => r.history));
	let selection = $state.raw<ReviewRow[]>([]);
	let index = $state(0);
	let selected = $derived(selection[index]);
	let open = $state(false);
	let next = $derived.by(() => {
		for (let step = 1; step < selection.length; step++) {
			const i = (index + step) % selection.length;
			if (!seen(selection[i])) return i;
		}
		return -1;
	});
	export function pick(row: ReviewRow, list: ReviewRow[] = items) {
		selection = [...list];
		index = list.indexOf(row);
		open = true;
	}
	export function start() {
		const list = groups.Priority.length ? groups.Priority : pending.length ? pending : rows;
		if (list.length) pick(list[0], list);
	}
	function toggle(advance = false) {
		const id = key(selected);
		if (reviewed.has(id)) reviewed.delete(id);
		else reviewed.add(id);
		if (advance) {
			const nextIndex = next;
			if (nextIndex === -1) open = false;
			else index = nextIndex;
		}
	}
	function change(tab: Filter) {
		filter = tab;
		page = 0;
	}
	function openTab(tab: ResultTab, filter?: string) {
		open = false;
		onTab(tab, filter);
	}
	function detail(r: ReviewRow) {
		const t = r.finding.tickets?.find((t) => t.external_key);
		if (t) return [t.external_key, t.remote_status].filter(Boolean).join(' · ');
		if (r.spread) return r.spread.previous + ' → ' + r.spread.current + ' hosts';
		if (r.history?.open_days) return r.history.open_days + 'd open';
		return evidenceLabel(r.finding.evidence) || r.finding.scanner;
	}
</script>

{#snippet severity(f: VulnerabilityRead)}
	<span
		class="inline-flex w-fit items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium {(
			SEVERITY_CHIP[f.severity] ?? SEVERITY_CHIP.unknown
		).chip}"><span class="size-1.5 rounded-full bg-current"></span>{severityLabel(f.severity)}</span
	>
{/snippet}
{#snippet why(row: ReviewRow)}
	{@const Icon = reasonIcons[row.reason]}
	<span
		class="inline-flex items-center gap-1.5 text-xs font-medium {row.reason === 'Returned'
			? 'text-sev-critical-ink'
			: row.reason === 'Listed in KEV' || row.spread
				? 'text-sev-high-ink'
				: row.reason === 'First seen' || row.reason === NEW_TEMPLATE
					? 'text-info'
					: 'text-muted-foreground'}"
	>
		<Icon class="size-3.5" />{row.reason}
	</span>
{/snippet}
{#snippet history(row: ReviewRow, large = false)}
	<span class="marks" class:large>
		{#each row.history?.cells ?? [] as cell, i (i)}
			{@const date = scans[i]?.started_at}
			{@const text = resultLabel(cell.state)}
			<span
				class="mark"
				title={(date ? formatDateTime(date) + ' · ' : '') + text}
				style:color={marks[cell.state]}
			>
				<span
					class="block"
					class:unknown={[
						FindingState.NOT_TESTED,
						FindingState.UNOBSERVED,
						FindingState.UNSEEN
					].includes(cell.state)}
				></span>
				{#if large}<span class="text-xs text-muted-foreground"
						>{date ? formatShortDate(date) : 'Run ' + (i + 1)}</span
					><span class="text-xs">{text}</span>{/if}
			</span>
		{:else}<span class="text-muted-foreground">—</span>{/each}
	</span>
{/snippet}

<Card.Root class="min-w-0 gap-0 overflow-hidden py-0">
	<div class="flex flex-wrap items-center justify-between gap-3 p-4">
		<div>
			<h3 class="font-semibold tracking-tight">Review queue</h3>
			<p class="mt-0.5 text-xs text-muted-foreground">
				{limited
					? 'Partial results'
					: active === 'Priority'
						? 'High severity, regressions, KEV and wider impact'
						: active === 'Reviewed'
							? 'Reviewed in this session'
							: 'Ordered by severity and evidence'}
			</p>
		</div>
		{#if rows.length}
			<div class="flex flex-wrap rounded-lg border bg-background p-0.5 text-xs">
				{#each tabs as tab (tab)}
					{#if tab !== 'New' || !baseline}
						<button
							type="button"
							aria-pressed={tab === active}
							onclick={() => change(tab)}
							class="rounded-md px-2 py-1.5 font-medium text-muted-foreground hover:text-foreground aria-pressed:bg-muted aria-pressed:text-foreground"
							>{tab}
							<span class="text-muted-foreground tabular-nums">{groups[tab].length}</span></button
						>
					{/if}
				{/each}
			</div>
		{/if}
	</div>
	{#if loading}
		<div class="grid gap-2 px-4 pb-4">
			{#each [1, 2, 3, 4, 5] as n (n)}<Skeleton class="h-12 w-full" />{/each}
		</div>
	{:else if failed}
		<div class="flex flex-wrap items-center gap-2 px-4 py-6 text-sm">
			Some findings could not be loaded.<Button variant="outline" size="sm" onclick={onRetry}
				>Retry</Button
			>
		</div>
	{/if}
	{#if !loading && items.length}
		<div class="queue" class:history-on={hasRuns}>
			<div class="line table-head border-y bg-muted/40 text-xs text-muted-foreground">
				<span>Severity</span><span>Finding / Web asset</span><span>Review reason</span
				>{#if hasRuns}<span class="runs">Last {scans.length} runs</span>{/if}
			</div>
			{#each items.slice(offset, offset + PAGE_SIZE) as row (key(row))}
				{@const f = row.finding}
				<button
					class="line border-b text-left transition-colors hover:bg-muted/50"
					onclick={() => pick(row)}
				>
					{@render severity(f)}
					<span class="finding grid min-w-0 gap-0.5">
						<span class="truncate text-sm font-medium" title={label(f)}>{label(f)}</span>
						<span class="truncate font-mono text-xs text-muted-foreground"
							>{originLabel(f) || f.ip || f.scanner}</span
						>
					</span>
					<span class="why grid min-w-0 gap-0.5"
						>{@render why(row)}<span class="truncate text-xs text-muted-foreground"
							>{detail(row)}</span
						></span
					>
					{#if hasRuns}<span class="runs">{@render history(row)}</span>{/if}
					<ChevronRight class="size-4 text-muted-foreground" />
				</button>
			{/each}
		</div>
	{:else if !loading && !failed}
		<div
			class="flex min-h-32 flex-1 flex-col items-center justify-center gap-2 border-y p-5 text-center text-sm text-muted-foreground"
		>
			{#if !rows.length}
				{#if !vulns}Finding summary unavailable.
				{:else if !vulns.ran}Vulnerability scan not run.
				{:else if vulns.total}No findings available in this preview.
				{:else}
					No findings recorded.
					{#if vulns.coverage.some((row) => row.status !== CoverageStatus.COMPLETED)}
						<span class="text-warning">Incomplete scanner coverage.</span>
					{/if}
				{/if}
			{:else if active === 'Reviewed'}No reviewed findings
			{:else}No pending items in this view.{#if pending.length}<Button
						size="sm"
						variant="outline"
						onclick={() => change('Pending')}>View pending</Button
					>{/if}{/if}
		</div>
	{/if}
	<div
		class="mt-auto flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs text-muted-foreground"
	>
		<div class="flex items-center gap-1">
			{#if items.length}<span class="mr-2"
					>{offset + 1}–{Math.min(offset + PAGE_SIZE, items.length)} of {items.length}</span
				>
				<Button
					variant="outline"
					class="size-7"
					aria-label="Previous page"
					disabled={!offset}
					onclick={() => (page = offset / PAGE_SIZE - 1)}><ChevronLeft /></Button
				>
				<Button
					variant="outline"
					class="size-7"
					aria-label="Next page"
					disabled={offset + PAGE_SIZE >= items.length}
					onclick={() => (page = offset / PAGE_SIZE + 1)}><ChevronRight /></Button
				>{/if}
		</div>
		{#if rows.length || vulns?.ran}<Button
				variant="link"
				size="sm"
				onclick={() => onTab('vulnerabilities')}>All findings <ArrowRight /></Button
			>{/if}
	</div>
</Card.Root>

<Sheet.Root bind:open>
	<Sheet.Content size="lg" class="gap-0">
		{#if selected}
			{@const f = selected.finding}
			<Sheet.Header class="flex-row items-center justify-between gap-2 border-b pr-12">
				<Sheet.Title>Finding review</Sheet.Title>
				<div class="flex items-center gap-2 text-xs text-muted-foreground">
					{index + 1} of {selection.length}
					<Button
						size="icon"
						class="size-7"
						variant="ghost"
						aria-label="Previous finding"
						disabled={!index}
						onclick={() => index--}><ChevronLeft /></Button
					>
					<Button
						size="icon"
						class="size-7"
						variant="ghost"
						aria-label="Next finding"
						disabled={index + 1 >= selection.length}
						onclick={() => index++}><ChevronRight /></Button
					>
				</div>
			</Sheet.Header>
			{#key key(selected)}
				<div class="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-5">
					<div class="flex flex-wrap items-center gap-3">
						{@render severity(f)}{@render why(selected)}
						{#if seen(selected)}<span class="flex items-center gap-1 text-xs text-success"
								><CircleCheck class="size-4" />Reviewed</span
							>{/if}
					</div>
					<div>
						<h3 class="text-xl font-semibold tracking-tight wrap-anywhere">{label(f)}</h3>
						{#if f.host}<button
								class="mt-1 font-mono text-xs wrap-anywhere text-primary hover:underline"
								onclick={() => openTab('web-assets', exactToken('host', f.host!))}>{f.host}</button
							>{/if}
					</div>
					{#if selected.history}
						<div class="grid gap-3 border-y py-4">
							<div class="flex justify-between gap-2 text-sm">
								<b>Review reason</b>{#if selected.history.open_days != null}<span
										class="text-xs text-muted-foreground"
										>{selected.history.open_days === 0
											? 'Under a day open'
											: plural(selected.history.open_days, 'day') + ' open'}</span
									>{/if}
							</div>
							{#if scans.length > 1}{@render history(selected, true)}{/if}
							<p class="text-sm text-muted-foreground">
								{#if selected.reason === 'Returned'}Observed again after a clean retest.
								{:else if selected.reason === NEW_TEMPLATE}Template first recorded in this scan. The
									exposure may be older.
								{:else if selected.spread}Affected hosts · {selected.spread.current} now, {selected
										.spread.previous} in the previous scan
								{:else if selected.reason === 'Listed in KEV'}A linked CVE is in the Known Exploited
									Vulnerabilities catalog.
								{:else if selected.reason === 'Baseline'}This is the first scan in the available
									history.
								{:else if selected.reason === 'Seen again'}Also observed on the preceding run.{#if selected.history.first_seen_at}
										First seen {formatDateTime(selected.history.first_seen_at)}.{/if}
								{:else if selected.history.first_seen_at}First seen {formatDateTime(
										selected.history.first_seen_at
									)}.{/if}
							</p>
						</div>
					{/if}
					{#if f.tickets?.length}
						<div class="flex flex-wrap items-center gap-2">
							{#each f.tickets as t (t.issue_id)}
								<TicketChip
									state={t.state}
									externalKey={t.external_key}
									url={t.url}
									remoteStatus={t.remote_status}
									remoteCategory={t.remote_category}
									trackerName={t.tracker_name}
									error={t.error}
								/>
							{/each}
						</div>
					{/if}
					<div class="space-y-2 text-sm wrap-anywhere">
						<h4 class="font-semibold">Evidence</h4>
						<p class="text-muted-foreground">
							{evidenceLabel(f.evidence) || 'Evidence'} · {f.scanner} · {formatDateTime(
								f.observed_at ?? f.discovered_at
							)}
						</p>
						{#if f.description}<p>{f.description}</p>{/if}
						{#if f.cve_ids.length}<p class="font-mono text-xs">{f.cve_ids.join(' · ')}</p>{/if}
						{#if f.remediation}<h4 class="mt-4 font-semibold">Remediation</h4>
							<p>{f.remediation}</p>{/if}
					</div>
					<Button
						href={ROUTES.scanTab(scanId, 'vulnerabilities', { vuln_view: 'findings', vuln: f.id })}
						variant="outline"
						class="w-fit"
						onclick={() => (open = false)}>Full evidence and triage <ArrowRight /></Button
					>
					<Sheet.Description
						>Review progress applies to this view only. Triage and ticket status are unchanged.</Sheet.Description
					>
				</div>
			{/key}
			<Sheet.Footer class="flex-row flex-wrap justify-end border-t">
				<Button variant="outline" onclick={() => toggle()}
					>{seen(selected) ? 'Undo review' : 'Mark reviewed'}</Button
				>
				{#if !seen(selected)}<Button onclick={() => toggle(true)}
						>{next >= 0 ? 'Mark reviewed and continue' : 'Finish review'}<ArrowRight /></Button
					>{/if}
			</Sheet.Footer>
		{/if}
	</Sheet.Content>
</Sheet.Root>

<style>
	.queue {
		container-type: inline-size;
	}
	.line {
		display: grid;
		grid-template-columns: 5.4rem minmax(0, 1fr) 8rem 1rem;
		gap: 0.65rem;
		width: 100%;
		padding: 0.65rem 1.1rem;
		align-items: center;
	}
	.history-on .line {
		grid-template-columns: 5.4rem minmax(0, 1fr) 8rem 6rem 1rem;
	}
	.line.table-head {
		padding-block: 0.45rem;
	}
	.marks {
		display: flex;
		gap: 4px;
	}
	.mark {
		display: grid;
		text-align: center;
		justify-items: center;
		gap: 0.3rem;
	}
	.mark .block {
		width: 0.8rem;
		height: 0.9rem;
		border-radius: 3px;
		border: 1px solid color-mix(in srgb, currentColor 60%, transparent);
		background: color-mix(in srgb, currentColor 25%, transparent);
	}
	.mark:last-child .block {
		background: currentColor;
	}
	.mark .block.unknown {
		background: repeating-linear-gradient(125deg, transparent 0 2px, currentColor 2px 3px);
		opacity: 0.6;
	}
	.large .mark {
		flex: 1;
		min-width: 0;
		overflow-wrap: anywhere;
	}
	.large .block {
		height: 1.2rem;
		width: 1.2rem;
	}
	@container (max-width:660px) {
		.history-on .line {
			grid-template-columns: 5rem minmax(0, 1fr) 7rem 1rem;
		}
		.runs {
			display: none;
		}
	}
	@container (max-width:510px) {
		.line.table-head {
			display: none;
		}
		.line,
		.history-on .line {
			grid-template-columns: 5rem minmax(0, 1fr) 1rem;
			gap: 0.5rem;
			padding: 0.8rem;
		}
		.line .finding {
			grid-row: 2;
			grid-column: 1/3;
		}
		.line .finding span:first-child {
			white-space: normal;
			overflow-wrap: anywhere;
		}
		.why {
			grid-column: 2/4;
			grid-row: 1;
			display: flex;
			flex-wrap: wrap;
			align-items: center;
			column-gap: 0.5rem;
		}
	}
</style>
