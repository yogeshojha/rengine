<script lang="ts">
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ChevronUp from '@lucide/svelte/icons/chevron-up';
	import GitCompareArrows from '@lucide/svelte/icons/git-compare-arrows';
	import History from '@lucide/svelte/icons/history';
	import ScanStatusBadge from '$lib/components/scan-status-badge.svelte';
	import { Severity } from '$lib/config/vulnerabilities';
	import type { BriefingData } from './briefing';
	import Hint from '$lib/components/hint.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { Button } from '$lib/components/ui/button';
	import * as Collapsible from '$lib/components/ui/collapsible';
	import { ROUTES } from '$lib/config/routes';
	import { WINDOWS } from '$lib/config/windows';
	import { SURFACE_ORDER } from '$lib/config/surface';
	import { bgpApplies, dnsApplies, type Target } from '$lib/types/target';
	import { TaskStatus } from '$lib/types/task-status';
	import type { PaginatedResponse } from '$lib/types/pagination';
	import type { ScanRead } from '$lib/types/scan';
	import type { TargetSummaryRead } from '$lib/types/target-summary';
	import type { LiveRun } from '$lib/stores/live-scans.svelte';
	import { durationLabel, SCAN_STATUS_LABEL } from '$lib/utilities/scan-status';
	import { formatClock, formatShortDate, runLabel } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import { completedCensusRuns } from './derive';
	import { previousRun, runCount, runEvent, started, webChange } from './history';
	import RunsCell from './runs-cell.svelte';

	interface Props {
		target: Target;
		creator: string | null;
		summary: TargetSummaryRead | null;
		history: ScanRead[];
		total: number | null;
		loaded: boolean;
		loadPage: (page: number) => Promise<PaginatedResponse<ScanRead>>;
		vulns: BriefingData['vulns'];
		run: LiveRun | undefined;
		now: number;
	}
	let { target, creator, summary, history, total, loaded, loadPage, vulns, run, now }: Props =
		$props();

	const MAX_VISIBLE = 8;
	let open = $state(false);
	let width = $state(0);
	let selectedId = $state<string | null>(null);
	let offset = $state(0);
	let older = $state.raw<ScanRead[]>([]);
	let loading = $state(false);
	let failed = $state(false);
	let page = $state(1);

	let size = $derived(Math.max(1, Math.min(MAX_VISIBLE, Math.floor(width / 90))));
	let runs = $derived([...history, ...older]);
	let visible = $derived(open ? runs.slice(offset, offset + size).reverse() : []);
	let selected = $derived(visible.find((s) => s.id === selectedId));
	let finding = $derived(
		selected && selected.id === summary?.risk.scan_id && selected.status === 'completed'
			? vulns?.top_findings.find((f) => f.severity === Severity.CRITICAL)
			: null
	);
	let rescans = $derived(total && summary ? total - summary.scans_total : 0);
	let countLabel = $derived(
		total !== null
			? rescans > 0
				? plural(total - rescans, 'scan') + ' · ' + plural(rescans, 'rescan')
				: plural(total, 'run')
			: ''
	);
	let chartRuns = $derived(completedCensusRuns(runs.slice(offset, offset + history.length)));
	let hasOlder = $derived(offset + size < (total ?? 0));
	let hasNewer = $derived(offset > 0);

	async function move(next: number) {
		failed = false;
		if (next > offset && next + size >= runs.length && runs.length < (total ?? 0)) {
			loading = true;
			try {
				const res = await loadPage(page + 1);
				const seen = new Set(runs.map((s) => s.id));
				older = [...older, ...res.items.filter((s) => !seen.has(s.id))];
				page = res.page;
				if (!open) return;
			} catch {
				failed = true;
				return;
			} finally {
				loading = false;
			}
		}
		selectedId = null;
		offset = next;
	}

	function eventFor(scan: ScanRead) {
		return runEvent(scan, summary?.risk.scan_id === scan.id ? vulns?.targets_dropped : 0);
	}

	function metadata(scan: ScanRead) {
		const duration = durationLabel(scan, now);
		return [
			scan.engine_name,
			scan.context_name,
			scan.id === summary?.latest_scan?.id && run?.stage?.title,
			duration !== '—' && duration
		]
			.filter(Boolean)
			.join(' · ');
	}

	function preview(scan: ScanRead) {
		const at = started(scan);
		const event = eventFor(scan);
		return [
			formatShortDate(at),
			formatClock(at),
			SCAN_STATUS_LABEL[scan.status],
			metadata(scan),
			scan.is_first_scan && scan.scope === 'full' && scan.status === 'completed' && event.label,
			event.detail
		]
			.filter(Boolean)
			.join(' · ');
	}

	function closeDetail() {
		document.getElementById('history-' + selectedId)?.focus();
		selectedId = null;
	}
	let enrichment = $derived.by(() => {
		const parts: string[] = [];
		const t = target.target_type;
		const state = (st: TaskStatus) =>
			st === TaskStatus.NOT_APPLICABLE || st === TaskStatus.SKIPPED
				? ''
				: st === TaskStatus.FAILED
					? 'failed'
					: st === TaskStatus.SUCCESS
						? 'enriched'
						: 'pending';
		const add = (label: string, st: TaskStatus) => {
			const word = state(st);
			if (word) parts.push(`${label} ${word}`);
		};
		if (dnsApplies(t)) add('DNS', target.dns_status);
		add('WHOIS', target.whois_status);
		if (bgpApplies(t)) add('BGP', target.bgp_status);
		return parts.join(' · ');
	});
</script>

<div bind:clientWidth={width}>
	<Collapsible.Root
		bind:open
		onOpenChange={(value) => {
			if (!value) {
				selectedId = null;
				offset = 0;
				failed = false;
			}
		}}
	>
		<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
			<Collapsible.Trigger
				data-widget="Scan history"
				class="group flex min-h-9 items-center gap-2 rounded-md text-sm font-medium hover:text-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none {open
					? ''
					: 'w-full'}"
			>
				<History class="size-4 text-primary" />
				Scan history
				{#if !open}
					{#if total !== null}
						<span class="text-xs font-normal text-muted-foreground tabular-nums">{countLabel}</span>
					{/if}
					<span class="ml-1 hidden items-center lg:flex" aria-hidden="true">
						{#each history.slice(0, MAX_VISIBLE).reverse() as scan (scan.id)}
							{@const event = eventFor(scan)}
							{@const Icon = event.icon}
							<Hint text={preview(scan)}>
								{#snippet child(props)}
									<span {...props} tabindex="-1" class="grid size-6 place-items-center">
										<span class="grid size-5 place-items-center rounded-full {event.tone}"
											><Icon class="size-3.5" /></span
										>
									</span>
								{/snippet}
							</Hint>
						{/each}
					</span>
					<span
						class="ml-auto hidden text-xs text-muted-foreground group-hover:text-primary sm:block"
						>Show history</span
					>
					<ChevronDown class="size-4 max-sm:ml-auto" />
				{:else}
					<ChevronUp class="size-4 text-muted-foreground" />
				{/if}
			</Collapsible.Trigger>
			{#if open}
				{#if total && (hasOlder || hasNewer)}
					<div class="flex items-center gap-1 border-l pl-3">
						<span aria-live="polite" class="mr-1 text-xs text-muted-foreground tabular-nums">
							{formatCount(total - offset - visible.length + 1)}–{formatCount(total - offset)} of {formatCount(
								total
							)}
						</span>
						<Button
							size="icon-sm"
							variant="outline"
							aria-label="Older runs"
							disabled={loading || !hasOlder}
							onclick={() => move(offset + size)}><ChevronLeft /></Button
						>
						<Button
							size="icon-sm"
							variant="outline"
							aria-label="Newer runs"
							disabled={loading || !hasNewer}
							onclick={() => move(Math.max(0, offset - size))}><ChevronRight /></Button
						>
					</div>
				{:else if total}
					<span class="text-xs text-muted-foreground">{countLabel}</span>
				{/if}
				<div class="ml-auto flex items-center gap-4 text-xs">
					<a
						class="hit-line inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
						href={ROUTES.whatsNew({ window: WINDOWS['30d'].key, target: target.id })}
						>What's new <ArrowUpRight class="size-3.5" /></a
					>
					<a
						class="hit-line inline-flex items-center gap-1 font-medium text-primary"
						href={ROUTES.scansForTarget(target.id)}>All runs <ArrowUpRight class="size-3.5" /></a
					>
				</div>
			{/if}
		</div>
		<Collapsible.Content aria-busy={loading || !loaded}>
			{#if !loaded}
				<Skeleton class="my-2 h-20 rounded-lg" />
			{:else if failed || total === null}
				<p role="alert" class="py-2 text-sm text-destructive">Scan history unavailable.</p>
			{:else if !total}
				<p class="py-2 text-sm text-muted-foreground">No scans yet</p>
			{/if}
			{#if visible.length}
				<ol aria-label="Scan timeline" class="my-2 flex justify-center">
					{#each visible as scan, i (scan.id)}
						{@const event = eventFor(scan)}
						{@const Icon = event.icon}
						{@const active = selectedId === scan.id}
						{@const at = started(scan)}
						{@const about = preview(scan)}
						<li class="relative min-w-0 flex-1">
							<div
								class="absolute inset-x-0 top-1/2 border-t {i === 0 ? 'left-1/2' : ''} {i ===
								visible.length - 1
									? 'right-1/2'
									: ''}"
							></div>
							<Hint text={about}>
								{#snippet child(props)}
									<button
										{...props}
										id={'history-' + scan.id}
										type="button"
										class="relative mx-auto flex w-full items-center gap-2 rounded-lg border py-2 text-xs {visible.length ===
										1
											? 'justify-center'
											: 'max-w-48 flex-col'} transition-colors hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none {active
											? 'border-primary/60 bg-primary/5'
											: 'border-transparent'}"
										aria-label={about}
										aria-expanded={active}
										onclick={() => (selectedId = active ? null : scan.id)}
									>
										<span
											class="font-medium tabular-nums {active || scan.id === runs[0]?.id
												? 'text-primary'
												: ''}"
										>
											{runLabel(at, i ? started(visible[i - 1]) : undefined)}
										</span>
										<span class="rounded-full bg-card ring-2 ring-card">
											<span
												class="grid size-7 place-items-center rounded-full ring-1 ring-inset ring-current/15 {event.tone}"
												><Icon class="size-3.5" /></span
											>
										</span>
										<span
											class="font-medium {scan.is_first_scan && scan.status === 'completed'
												? 'text-muted-foreground'
												: event.tone} bg-transparent!">{event.label}</span
										>
									</button>
								{/snippet}
							</Hint>
						</li>
					{/each}
				</ol>
			{/if}
			{#if selected}
				{@const scan = selected}
				{@const at = started(scan)}
				{@const previous = previousRun(runs, scan)}
				{@const event = eventFor(scan)}
				{@const change = webChange(scan)}
				<div
					class="grid gap-4 border-t py-4 {chartRuns.length >= 2
						? 'lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]'
						: ''}"
				>
					<div class="flex min-w-0 flex-col gap-2 text-xs">
						<div class="flex flex-wrap items-center gap-2">
							<strong class="font-semibold">{formatShortDate(at)}</strong>
							<span class="text-muted-foreground">{formatClock(at)}</span>
							<ScanStatusBadge status={scan.status} class="rounded-md px-1.5 text-2xs" />
						</div>
						<p class="wrap-anywhere text-muted-foreground">{metadata(scan)}</p>
						{#if scan.status === 'failed' && scan.error}
							<p class="text-sm wrap-anywhere text-destructive">{scan.error}</p>
						{:else if event.detail}
							{@const Icon = event.icon}
							<p class="flex items-center gap-1.5 text-sm font-medium">
								<Icon class="size-4 shrink-0 {event.tone} bg-transparent!" />{event.detail}
							</p>
						{/if}
						{#if finding}
							<p class="wrap-anywhere text-muted-foreground">
								{finding.name || finding.template_id}
								{#if finding.host}<span class="mt-0.5 block font-mono">{finding.host}</span>{/if}
							</p>
						{/if}
						{#if change && change.detail !== event.detail}
							<p class="flex items-center gap-1.5">
								<change.icon class="size-3.5 {change.tone} bg-transparent!" />{change.detail}
							</p>
						{:else if scan.scope === 'full' && scan.status === 'completed' && !scan.is_first_scan && scan.new_subdomains === 0 && scan.gone_subdomains === 0}
							<p class="text-muted-foreground">No web asset changes</p>
						{/if}
						<div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 empty:hidden">
							{#each SURFACE_ORDER.filter((s) => s.countColumns.length) as spec (spec.key)}
								{@const count = runCount(scan, spec, summary)}
								{#if count}
									{@const Icon = spec.icon}
									<a
										class="hit-line inline-flex items-center gap-1 text-muted-foreground hover:text-primary"
										href={ROUTES.scanTab(scan.id, spec.tab, spec.rowView)}
									>
										<Icon class="size-3.5" />{plural(count, spec.noun, spec.nounPlural)}
									</a>
								{/if}
							{/each}
						</div>
						<div class="mt-auto flex flex-wrap items-center gap-x-4 gap-y-2 pt-2 font-medium">
							<a
								class="hit-line inline-flex items-center gap-1 text-primary"
								href={ROUTES.scan(scan.id)}>Open scan <ArrowUpRight class="size-3.5" /></a
							>
							{#if previous}
								<a
									class="hit-line inline-flex items-center gap-1 text-muted-foreground hover:text-primary"
									href={ROUTES.compare(scan.id, previous.id)}
									><GitCompareArrows class="size-3.5" />Compare</a
								>
							{/if}
							{#if scan.parent_scan_id}
								<a
									class="hit-line inline-flex items-center gap-1 text-muted-foreground hover:text-primary"
									href={ROUTES.scan(scan.parent_scan_id)}
									>Parent scan <ArrowUpRight class="size-3.5" /></a
								>
							{/if}
							<Button
								variant="ghost"
								size="xs"
								class="ml-auto text-muted-foreground"
								onclick={closeDetail}><ChevronUp /> Close</Button
							>
						</div>
					</div>
					{#if chartRuns.length >= 2}
						<RunsCell runs={chartRuns} {summary} selectedId={scan.id} />
					{/if}
				</div>
			{/if}
			<p class="border-t py-2 text-xs wrap-anywhere text-muted-foreground">
				Target added{creator ? ` by ${creator}` : ''} · {formatShortDate(target.created_at)} · {formatClock(
					target.created_at
				)}{enrichment ? ` · ${enrichment}` : ''}
			</p>
		</Collapsible.Content>
	</Collapsible.Root>
</div>
