<script lang="ts">
	import Cell from '$lib/components/cell.svelte';
	import Hint from '$lib/components/hint.svelte';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE, SURFACE_ORDER, SurfaceDimension } from '$lib/config/surface';
	import { formatClock, formatDayOrDate, formatShortDate } from '$lib/utilities/dates';
	import { COMPACT_FROM_SHORT, compactCount, formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import { countTicks } from '$lib/utilities/ticks';
	import type { ScanRead } from '$lib/types/scan';
	import { completedCensusRuns } from './derive';

	interface Props {
		history: ScanRead[];
		targetId: string;
		class?: string;
	}

	let { history, targetId, class: className = '' }: Props = $props();

	const H = 150;
	const LABEL_GAP = 64;
	const PAD = { top: 6, left: 34, right: 8, bottom: 22 };

	let dimension = $state<SurfaceDimension>(SurfaceDimension.WEB_ASSETS);
	let spec = $derived(SURFACE[dimension]);
	let dimensions = $derived(SURFACE_ORDER.filter((s) => s.countColumns.length > 0));

	let runs = $derived(completedCensusRuns(history));
	let points = $derived(
		runs.map((s) => ({
			scan: s,
			value: Number(s[spec.countColumns[0]] ?? 0),
			at: s.started_at ?? s.created_at
		}))
	);
	let width = $state(320);
	let max = $derived(Math.max(1, ...points.map((p) => p.value)));
	let plotW = $derived(Math.max(1, width - PAD.left - PAD.right));
	const plotH = H - PAD.top - PAD.bottom;
	let slot = $derived(plotW / Math.max(1, points.length));
	let barW = $derived(Math.max(4, Math.min(28, slot * 0.55)));
	const y = (v: number) => PAD.top + plotH - (v / max) * plotH;
	let ticks = $derived(countTicks(max).map((v) => ({ v, y: y(v) })));
	const dayOf = (at: string) => new Date(at).toDateString();
	let labels = $derived.by(() => {
		const out: Record<string, string> = {};
		let edge = Infinity;
		for (let i = points.length - 1; i >= 0; i--) {
			const x = PAD.left + i * slot + slot / 2;
			if (edge - x < LABEL_GAP) continue;
			const p = points[i];
			const repeats = i > 0 && dayOf(points[i - 1].at) === dayOf(p.at);
			out[p.scan.id] = repeats ? formatClock(p.at) : formatDayOrDate(p.at);
			edge = x;
		}
		return out;
	});
	let first = $derived(points[0]?.value ?? 0);
	let last = $derived(points.at(-1)?.value ?? 0);
</script>

<Cell
	skeleton="bars"
	id="runs"
	title="Surface by run"
	description="{spec.label} per completed run"
	href={ROUTES.scansForTarget(targetId)}
	hrefLabel="All runs"
	class={className}
>
	{#snippet tools()}
		<ToggleGroup.Root
			type="single"
			variant="outline"
			size="sm"
			value={dimension}
			onValueChange={(v) => v && (dimension = v as SurfaceDimension)}
			aria-label="Dimension"
		>
			{#each dimensions as d (d.key)}
				{@const Icon = d.icon}
				<Hint text={d.label}>
					{#snippet child(props)}
						<ToggleGroup.Item {...props} value={d.key} class="size-7 px-0" aria-label={d.label}>
							<Icon class="size-3.5" />
						</ToggleGroup.Item>
					{/snippet}
				</Hint>
			{/each}
		</ToggleGroup.Root>
	{/snippet}
	{#if points.every((p) => p.value === 0)}
		<span class="text-sm text-muted-foreground">No {spec.nounPlural}</span>
	{:else}
		<div bind:clientWidth={width}>
			<svg
				viewBox="0 0 {width} {H}"
				class="h-[150px] w-full"
				role="group"
				aria-label="{spec.label} per completed run, {plural(points.length, 'run')}"
			>
				{#each ticks as t (t.v)}
					<line x1={PAD.left} x2={width - PAD.right} y1={t.y} y2={t.y} class="stroke-border/60" />
					<text
						x={PAD.left - 6}
						y={t.y + 3}
						text-anchor="end"
						class="fill-muted-foreground text-2xs">{compactCount(t.v, COMPACT_FROM_SHORT)}</text
					>
				{/each}
				{#each points as p, i (p.scan.id)}
					{@const x = PAD.left + i * slot + slot / 2}
					{@const about = `${formatCount(p.value)} ${spec.nounPlural} · ${p.scan.engine_name} · ${formatShortDate(p.at)}`}
					<a href={ROUTES.scanTab(p.scan.id, spec.tab)} aria-label={about}>
						<title>{about}</title>
						<rect
							x={x - barW / 2}
							y={y(p.value)}
							width={barW}
							height={Math.max(p.value ? 2 : 0, PAD.top + plotH - y(p.value))}
							rx="2"
							class="fill-series transition-opacity hover:opacity-80"
						/>
					</a>
					{#if labels[p.scan.id]}
						<text {x} y={H - 6} text-anchor="middle" class="fill-muted-foreground text-2xs">
							{labels[p.scan.id]}
						</text>
					{/if}
				{/each}
			</svg>
		</div>
	{/if}
	{#snippet footer()}
		<span class="tabular-nums">
			{formatCount(first)} → {formatCount(last)} over {plural(points.length, 'run')}
		</span>
	{/snippet}
</Cell>
