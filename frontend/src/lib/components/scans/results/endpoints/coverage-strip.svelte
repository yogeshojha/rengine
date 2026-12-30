<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import CircleSlash from '@lucide/svelte/icons/circle-slash';
	import Info from '@lucide/svelte/icons/info';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Popover from '$lib/components/ui/popover';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { COVERAGE_STATUS_LABELS } from '$lib/config/vulnerabilities';
	import {
		NOISE_RULE_LABELS,
		NOISE_RULE_ORDER,
		PROBE_COVERAGE_SOURCE
	} from '$lib/config/endpoints';
	import type { EndpointCoverageRead, EndpointSummary } from '$lib/utilities/endpoints';
	import { plural, pluralWord } from '$lib/utilities/strings';

	interface Props {
		coverage: EndpointCoverageRead[];
		summary: EndpointSummary | null;
		projectWide?: boolean;
		hidden?: number;
		rootOnly?: number;
		onShowStatic?: () => void;
		onShowRootOnly?: () => void;
		onShowNew?: () => void;
		onShowGone?: () => void;
		gone?: number | null;
	}

	let {
		coverage,
		summary,
		projectWide = false,
		hidden = 0,
		rootOnly = 0,
		onShowStatic,
		onShowRootOnly,
		onShowNew,
		onShowGone,
		gone = null
	}: Props = $props();

	const n = (value: number | null | undefined) =>
		value === null || value === undefined ? null : formatCount(value);

	let ran = $derived(coverage.some((c) => c.status !== 'skipped') || (summary?.total ?? 0) > 0);
	let noAnswer = $derived(
		coverage
			.filter((c) => c.source === PROBE_COVERAGE_SOURCE)
			.reduce((n, c) => n + (c.errors ?? 0), 0)
	);
	let unverified = $derived(Math.max(0, (summary?.total ?? 0) - (summary?.probed ?? 0) - noAnswer));
	let capped = $derived(coverage.some((c) => c.capped));
	let dropped = $derived.by(() => {
		const totals: Record<string, number> = {};
		for (const row of coverage) {
			for (const [rule, count] of Object.entries(row.urls_dropped ?? {})) {
				totals[rule] = (totals[rule] ?? 0) + count;
			}
		}
		return totals;
	});
	let droppedTotal = $derived(Object.values(dropped).reduce((a, b) => a + b, 0));
	const droppedRows = (values: Record<string, number>) =>
		NOISE_RULE_ORDER.filter((rule) => (values[rule] ?? 0) > 0).map(
			(rule) => [NOISE_RULE_LABELS[rule], values[rule]] as const
		);
	let failed = $derived(coverage.some((c) => c.status === 'failed'));
	let Icon = $derived(!ran ? CircleSlash : failed || capped ? TriangleAlert : CircleCheck);
	let tone = $derived(
		!ran ? 'text-muted-foreground' : failed || capped ? 'text-warning' : 'text-muted-foreground'
	);
	let line = $derived.by(() => {
		if (!ran) return projectWide ? 'No endpoints discovered' : 'Not scanned';
		const parts: string[] = [];
		if (summary) {
			parts.push(
				`${plural(summary.total, 'endpoint')} across ${plural(summary.hosts, 'web asset')}`
			);
			parts.push(`${n(summary.probed)} verified`);
			if (noAnswer) parts.push(`${n(noAnswer)} no answer`);
			if (unverified) parts.push(`${n(unverified)} not checked`);
		}
		if (droppedTotal) parts.push(`${n(droppedTotal)} dropped as noise`);
		return parts.join(' · ');
	});
</script>

<div
	class="flex flex-wrap items-center gap-x-2 gap-y-1 border-b bg-muted/10 px-4 py-2 text-xs {tone}"
>
	<Icon class="size-3.5 shrink-0" />
	<span>{line}</span>
	{#if hidden > 0}
		<span>·</span>
		<button
			type="button"
			class="hit-24 rounded-sm text-primary hover:text-primary/80 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
			onclick={onShowStatic}
		>
			{n(hidden)} static hidden
		</button>
	{/if}
	{#if rootOnly > 0 && onShowRootOnly}
		<span>·</span>
		<button
			type="button"
			class="hit-24 rounded-sm text-primary hover:text-primary/80 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
			onclick={onShowRootOnly}
		>
			{n(rootOnly)} root-only {pluralWord(rootOnly, 'web asset')} hidden
		</button>
	{/if}
	{#if summary?.new && onShowNew}
		<span>·</span>
		<button
			type="button"
			class="hit-24 rounded-sm text-info hover:text-info/80 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
			onclick={onShowNew}
		>
			{n(summary.new)} new
		</button>
	{/if}
	{#if summary?.gone && onShowGone}
		<span>·</span>
		<button
			type="button"
			class="hit-24 rounded-sm text-foreground hover:text-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
			onclick={onShowGone}
		>
			{gone === null ? 'Gone' : `${n(gone)} gone`}
		</button>
	{/if}
	{#if coverage.length}
		<Popover.Root>
			<Popover.Trigger>
				{#snippet child({ props })}
					<Button
						{...props}
						variant="ghost"
						size="sm"
						class="h-6 px-1.5 text-xs font-normal text-muted-foreground hover:text-foreground"
					>
						<Info class="size-3" /> View coverage
					</Button>
				{/snippet}
			</Popover.Trigger>
			<Popover.Content class="w-[26rem] max-w-[calc(100vw-2rem)] p-0" align="start">
				<div class="border-b px-3 py-2">
					<p class="text-sm font-medium">Source coverage</p>
					<p class="text-xs text-muted-foreground">Blank counts were not reported.</p>
				</div>
				<ScrollArea class="[&_[data-slot=scroll-area-viewport]]:max-h-80">
					<div class="divide-y">
						{#each coverage as row (row.id)}
							<div class="px-3 py-2">
								<div class="flex items-baseline gap-2">
									<span class="text-sm font-medium">{row.label}</span>
									{#if row.tool}
										<span class="font-mono text-2xs text-muted-foreground">{row.tool}</span>
									{/if}
									<span
										class="ml-auto text-xs {row.status === 'failed'
											? 'text-destructive'
											: row.status === 'partial'
												? 'text-warning'
												: 'text-muted-foreground'}"
									>
										{COVERAGE_STATUS_LABELS[row.status] ?? row.status}
									</span>
								</div>
								<dl class="mt-1 grid grid-cols-2 gap-x-4 gap-y-0.5 text-xs">
									{#each [['Found', row.urls_found], ['Stored', row.urls_stored], ['Verified', row.urls_probed], ['Pages fetched', row.pages_fetched], ['Web assets', row.hosts_scanned], ['Depth reached', row.depth_reached], ['Errors', row.errors]] as [label, value] (label)}
										{#if value !== null && value !== undefined}
											<div class="flex justify-between gap-2">
												<dt class="text-muted-foreground">{label}</dt>
												<dd class="tabular-nums">{n(value as number)}</dd>
											</div>
										{/if}
									{/each}
								</dl>
								{#if droppedRows(row.urls_dropped ?? {}).length}
									<dl class="mt-1 grid grid-cols-2 gap-x-4 gap-y-0.5 border-t pt-1 text-xs">
										{#each droppedRows(row.urls_dropped ?? {}) as [label, value] (label)}
											<div class="flex justify-between gap-2">
												<dt class="text-muted-foreground">Dropped, {label.toLowerCase()}</dt>
												<dd class="tabular-nums">{n(value)}</dd>
											</div>
										{/each}
									</dl>
								{/if}
								{#if row.cap_reason}
									<p class="mt-1 text-2xs text-muted-foreground">{row.cap_reason}</p>
								{/if}
								{#if row.error}
									<p class="mt-1 text-2xs text-destructive">{row.error}</p>
								{/if}
							</div>
						{/each}
					</div>
				</ScrollArea>
			</Popover.Content>
		</Popover.Root>
	{/if}
</div>
