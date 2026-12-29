<script lang="ts">
	import SevCountChip from '$lib/components/sev-count-chip.svelte';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ChevronUp from '@lucide/svelte/icons/chevron-up';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Hint from '$lib/components/hint.svelte';
	import Stat from '$lib/components/stat.svelte';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { EVIDENCE_LABELS, Evidence } from '$lib/config/evidence';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import {
		SEVERITY_CHIP,
		SEVERITY_LABELS,
		SEVERITY_ORDER,
		Severity
	} from '$lib/config/vulnerabilities';
	import type { ScanVulnerabilities } from '$lib/utilities/vulns';

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const SHOWN = SEVERITY_ORDER.filter((s) => s !== Severity.UNKNOWN && s !== Severity.INFO);
	const BAR = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM];

	interface Props {
		overview: ScanVulnerabilities | null;
		counts: Record<string, number> | null;
		unit: string;
		severities: string[];
		newOn: boolean;
		kevOn: boolean;
		provenOn: boolean;
		hostOn: (host: string) => boolean;
		onSeverity: (severity: string) => void;
		onNew: () => void;
		onKev: () => void;
		onProven: () => void;
		onHost: (host: string) => void;
		/** the overview request failed: say so instead of loading forever */
		failed?: boolean;
		onRetry?: () => void;
		total?: boolean;
	}

	let {
		overview,
		counts,
		unit,
		severities,
		newOn,
		kevOn,
		provenOn,
		hostOn,
		onSeverity,
		onNew,
		onKev,
		onProven,
		onHost,
		failed = false,
		onRetry,
		total = true
	}: Props = $props();

	let open = $state(false);
	let hosts = $derived(overview?.top_hosts ?? []);
	let max = $derived(Math.max(1, ...hosts.map((h) => h.total)));
	let tested = $derived(overview?.scanned_hosts ?? 0);
	let anySeverity = $derived(SHOWN.some((s) => (counts?.[s] ?? 0) > 0 || severities.includes(s)));

	function count(h: (typeof hosts)[number], sev: string): number {
		return h.counts.find((c) => c.severity === sev)?.count ?? 0;
	}
</script>

{#snippet toggle(label: string, n: number, on: boolean, click: () => void, tone: string)}
	<Stat {label} value={n} {tone} pressed={on} onclick={click} />
{/snippet}

{#snippet sevChip(sev: string, small: boolean)}
	{@const n = counts?.[sev] ?? 0}
	{@const on = severities.includes(sev)}
	{#if n > 0 || on}
		<SevCountChip
			severity={sev}
			count={n}
			size={small ? 'sm' : 'default'}
			pressed={on}
			aria-label="{SEVERITY_LABELS[sev]}: {n}"
			onclick={() => onSeverity(sev)}
		/>
	{/if}
{/snippet}

{#snippet notLoaded()}
	<span class="flex items-center gap-2 text-xs text-muted-foreground" role="status">
		<TriangleAlert class="size-3.5 shrink-0 text-warning" />
		Overview not loaded
		{#if onRetry}
			<Button variant="outline" size="xs" onclick={() => onRetry()}>Retry</Button>
		{/if}
	</span>
{/snippet}

{#if !open}
	<div
		class="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border bg-card py-2 pr-2 pl-4 text-xs"
	>
		{#if overview}
			{#if total}
				<span class="text-muted-foreground">
					<span class="font-semibold text-foreground tabular-nums"
						>{formatCount(overview.total)}</span
					> open
				</span>
			{/if}
			<span class="text-muted-foreground">
				<span class="font-semibold text-foreground tabular-nums"
					>{formatCount(overview.affected_hosts)}</span
				>
				{overview.affected_hosts === 1 ? WEB.noun : WEB.nounPlural}
			</span>
			{#if overview.new_count || newOn}
				<button
					type="button"
					class="hit-line text-muted-foreground hover:text-foreground {newOn ? 'underline' : ''}"
					aria-pressed={newOn}
					onclick={onNew}
				>
					<span class="font-semibold text-info tabular-nums">{formatCount(overview.new_count)}</span
					>
					new
				</button>
			{/if}
			{#if overview.kev_count || kevOn}
				<button
					type="button"
					class="hit-line text-muted-foreground hover:text-foreground {kevOn ? 'underline' : ''}"
					aria-pressed={kevOn}
					onclick={onKev}
				>
					<span class="font-semibold text-destructive tabular-nums"
						>{formatCount(overview.kev_count)}</span
					> known exploited
				</button>
			{/if}
			{#if overview.proven_count || provenOn}
				<button
					type="button"
					class="hit-line text-muted-foreground hover:text-foreground {provenOn ? 'underline' : ''}"
					aria-pressed={provenOn}
					onclick={onProven}
				>
					<span class="font-semibold text-foreground tabular-nums"
						>{formatCount(overview.proven_count)}</span
					>
					{EVIDENCE_LABELS[Evidence.PROVEN].toLowerCase()}
				</button>
			{/if}
			<span class="flex flex-wrap items-center gap-1">
				{#each SHOWN as sev (sev)}
					{@render sevChip(sev, true)}
				{/each}
			</span>
		{:else if failed}
			{@render notLoaded()}
		{:else}
			<Skeleton class="h-4 w-64" />
		{/if}
		<Button
			variant="ghost"
			size="sm"
			class="ml-auto h-7 text-xs text-muted-foreground"
			onclick={() => (open = true)}
		>
			<ChevronDown class="size-3.5" /> Summary
		</Button>
	</div>
{:else}
	<div
		class="relative grid gap-x-8 gap-y-4 rounded-xl border bg-card px-4 py-4 lg:grid-cols-[auto_minmax(0,1fr)]"
	>
		<Hint text="Collapse summary">
			{#snippet child(props)}
				<Button
					{...props}
					variant="ghost"
					size="icon"
					class="absolute top-2 right-2 size-7 text-muted-foreground"
					aria-label="Collapse summary"
					onclick={() => (open = false)}
				>
					<ChevronUp class="size-4" />
				</Button>
			{/snippet}
		</Hint>
		<div class="flex min-w-0 flex-col gap-4">
			{#if !overview && failed}
				{@render notLoaded()}
			{:else if !overview}
				<div class="flex gap-8">
					{#each { length: 4 } as _, i (i)}
						<div class="flex flex-col gap-1.5">
							<Skeleton class="h-3 w-20" />
							<Skeleton class="h-7 w-14" />
						</div>
					{/each}
				</div>
			{:else}
				<div class="flex flex-wrap items-start gap-x-8 gap-y-3 pr-8 lg:pr-0">
					{#if total}
						<Stat
							label="Open findings"
							value={overview.total}
							caption={plural(overview.issues, 'finding type')}
						/>
					{/if}
					<Stat
						label="{WEB.nounPlural} affected"
						value={overview.affected_hosts}
						caption={tested ? `of ${formatCount(tested)} tested` : null}
					/>
					{#if overview.new_count || newOn}
						{@render toggle('New', overview.new_count, newOn, onNew, 'text-info')}
					{/if}
					{#if overview.kev_count || kevOn}
						{@render toggle(
							'Known exploited',
							overview.kev_count,
							kevOn,
							onKev,
							'text-destructive'
						)}
					{/if}
					{#if overview.proven_count || provenOn}
						{@render toggle(
							EVIDENCE_LABELS[Evidence.PROVEN],
							overview.proven_count,
							provenOn,
							onProven,
							'text-foreground'
						)}
					{/if}
				</div>
				<div class="flex flex-col gap-1" hidden={!anySeverity}>
					<span class="text-2xs tracking-wide text-muted-foreground uppercase">
						{unit} by severity
					</span>
					<div class="flex flex-wrap items-center gap-1.5">
						{#each SHOWN as sev (sev)}
							{@render sevChip(sev, false)}
						{/each}
					</div>
				</div>
			{/if}
		</div>

		<div class="flex min-w-0 flex-col gap-1.5">
			<div class="flex items-center justify-between gap-2 pr-8">
				<span class="text-2xs tracking-wide text-muted-foreground uppercase"
					>Most affected {WEB.nounPlural}</span
				>
				<span class="hidden items-center gap-2 text-2xs text-muted-foreground sm:flex">
					{#each BAR as sev (sev)}
						<span class="inline-flex items-center gap-1">
							<span class="size-2 rounded-sm {SEVERITY_CHIP[sev].edge}"></span>{SEVERITY_LABELS[
								sev
							]}
						</span>
					{/each}
				</span>
			</div>
			{#if !overview && failed}
				<span class="py-2 text-xs text-muted-foreground">Not loaded</span>
			{:else if !overview}
				{#each { length: 4 } as _, i (i)}
					<Skeleton class="h-5 w-full" />
				{/each}
			{:else if hosts.length === 0}
				<span class="py-2 text-xs text-muted-foreground">None</span>
			{:else}
				<ul class="flex flex-col">
					{#each hosts as h (h.host)}
						{@const on = hostOn(h.host)}
						<li>
							<button
								type="button"
								class="group/h grid w-full grid-cols-[minmax(0,1fr)_40%_2rem] sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_2.5rem] items-center gap-3 rounded px-1 py-1 text-left hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none {on
									? 'bg-muted'
									: ''}"
								aria-pressed={on}
								onclick={() => onHost(h.host)}
							>
								<span class="truncate font-mono text-xs group-hover/h:text-primary">{h.host}</span>
								<Hint
									text={h.counts.map((c) => `${c.count} ${c.label.toLowerCase()}`).join(' · ') ||
										`${h.total} lower severity`}
								>
									{#snippet child(props)}
										<span {...props} class="flex h-2.5 min-w-0 overflow-hidden rounded-sm bg-muted">
											{#each BAR as sev (sev)}
												{@const n = count(h, sev)}
												{#if n}
													<span
														class="h-full {SEVERITY_CHIP[sev].edge}"
														style="width: {(n / max) * 100}%"
													></span>
												{/if}
											{/each}
											<span
												class="h-full bg-muted-foreground/25"
												style="width: {((h.total - BAR.reduce((a, s) => a + count(h, s), 0)) /
													max) *
													100}%"
											></span>
										</span>
									{/snippet}
								</Hint>
								<span class="text-right text-xs tabular-nums">{h.total}</span>
							</button>
						</li>
					{/each}
				</ul>
			{/if}
		</div>
	</div>
{/if}
