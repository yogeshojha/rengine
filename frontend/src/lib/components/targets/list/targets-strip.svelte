<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import Stat from '$lib/components/stat.svelte';
	import SevCountChip from '$lib/components/sev-count-chip.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { SEVERITY_LABELS, Severity } from '$lib/config/vulnerabilities';
	import {
		SIGNAL_LABELS,
		type SignalFilter,
		type TargetSummary
	} from '$lib/utilities/target-signals';

	interface Props {
		loading?: boolean;
		summary: TargetSummary;
		live: number;
		active: SignalFilter | null;
		onSignal: (signal: SignalFilter | null) => void;
	}

	let { loading = false, summary, live, active, onSignal }: Props = $props();

	const FINDINGS: { signal: SignalFilter; sev: string }[] = [
		{ signal: 'critical', sev: Severity.CRITICAL },
		{ signal: 'high', sev: Severity.HIGH },
		{ signal: 'medium', sev: Severity.MEDIUM }
	];
	const GROUPS: { label: string; chips: { signal: SignalFilter; tone: string }[] }[] = [
		{
			label: 'Enrichment',
			chips: [
				{ signal: 'attention', tone: 'text-destructive' },
				{ signal: 'expiring', tone: 'text-warning' },
				{ signal: 'awaiting', tone: 'text-info' }
			]
		},
		{ label: 'Monitoring', chips: [{ signal: 'monitored', tone: 'text-foreground' }] }
	];

	let groups = $derived(
		GROUPS.filter((g) => g.chips.some((c) => summary[c.signal] > 0 || active === c.signal))
	);
</script>

{#snippet stat(label: string, signal: SignalFilter | null, n: number, tone: string, sub = '')}
	{@const on = signal === null ? active === null : active === signal}
	<Stat
		{label}
		value={n}
		{tone}
		caption={sub}
		pressed={on && signal !== null}
		aria-pressed={on}
		onclick={() => onSignal(signal === null || on ? null : signal)}
	/>
{/snippet}

{#if loading}
	<div class="flex flex-wrap items-start gap-x-8 gap-y-4 border-b px-4 py-4" aria-busy="true">
		{#each ['w-16', 'w-20', 'w-24'] as w (w)}
			<div class="flex flex-col gap-1.5">
				<Skeleton class="h-3 {w}" />
				<Skeleton class="h-7 w-10" />
			</div>
		{/each}
		<div class="flex flex-col gap-1.5">
			<Skeleton class="h-3 w-20" />
			<div class="flex gap-1.5">
				<Skeleton class="h-8 w-20 rounded-md" />
				<Skeleton class="h-8 w-16 rounded-md" />
				<Skeleton class="h-8 w-20 rounded-md" />
			</div>
		</div>
		<div class="flex flex-col gap-1.5 lg:ml-auto">
			<Skeleton class="h-3 w-20" />
			<div class="flex gap-1.5">
				{#each ['w-32', 'w-20', 'w-24'] as w, i (i)}
					<Skeleton class="h-8 {w} rounded-md" />
				{/each}
			</div>
		</div>
	</div>
{:else}
	<div class="flex flex-wrap items-start gap-x-8 gap-y-4 border-b px-4 py-4">
		{@render stat(
			'Targets',
			null,
			summary.total,
			'text-foreground',
			live ? `${live} scanning` : ''
		)}
		{@render stat(SIGNAL_LABELS.unscanned, 'unscanned', summary.unscanned, 'text-foreground')}
		{@render stat(SIGNAL_LABELS.stale, 'stale', summary.stale, 'text-warning')}
		{#if FINDINGS.some((f) => summary[f.signal] > 0 || active === f.signal)}
			<div class="flex flex-col gap-1">
				<span class="text-2xs tracking-wide text-muted-foreground uppercase">With findings</span>
				<div class="flex items-center gap-1.5">
					{#each FINDINGS as f (f.signal)}
						{@const on = active === f.signal}
						{#if summary[f.signal] > 0 || on}
							<SevCountChip
								severity={f.sev}
								count={summary[f.signal]}
								pressed={on}
								aria-label="Targets with {SEVERITY_LABELS[f.sev].toLowerCase()} findings: {summary[
									f.signal
								]}"
								onclick={() => onSignal(on ? null : f.signal)}
							/>
						{/if}
					{/each}
				</div>
			</div>
		{/if}
		{#each groups as group, i (group.label)}
			<div class={['flex flex-col gap-1', i === 0 && 'lg:ml-auto']}>
				<span class="text-2xs tracking-wide text-muted-foreground uppercase">{group.label}</span>
				<div class="flex flex-wrap items-center gap-1.5">
					{#each group.chips as e (e.signal)}
						{@const on = active === e.signal}
						{@const n = summary[e.signal]}
						{#if n > 0 || on}
							<button
								type="button"
								class="inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none {on
									? 'border-foreground/40 bg-muted'
									: 'border-border hover:border-foreground/30'}"
								aria-pressed={on}
								onclick={() => onSignal(on ? null : e.signal)}
							>
								<span class="text-muted-foreground">{SIGNAL_LABELS[e.signal]}</span>
								<span class="font-semibold tabular-nums {n ? e.tone : ''}">{formatCount(n)}</span>
							</button>
						{/if}
					{/each}
				</div>
			</div>
		{/each}
	</div>
{/if}
