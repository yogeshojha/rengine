<script lang="ts">
	import Hint from '$lib/components/hint.svelte';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE, SURFACE_ORDER, SurfaceDimension } from '$lib/config/surface';
	import { formatClock, formatShortDate, runLabel } from '$lib/utilities/dates';
	import { COMPACT_FROM_SHORT, compactCount, formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import type { ScanRead } from '$lib/types/scan';
	import type { TargetSummaryRead } from '$lib/types/target-summary';
	import { runCount, started } from './history';

	interface Props {
		runs: ScanRead[];
		selectedId: string;
		summary: TargetSummaryRead | null;
	}
	let { runs, selectedId, summary }: Props = $props();

	let dimension = $state<SurfaceDimension>(SurfaceDimension.WEB_ASSETS);
	let spec = $derived(SURFACE[dimension]);
	const dimensions = SURFACE_ORDER.filter((s) => s.countColumns.length);
	let points = $derived(
		runs.map((scan) => ({ scan, value: runCount(scan, spec, summary), at: started(scan) }))
	);
	let max = $derived(Math.max(1, ...points.map((p) => p.value ?? 0)));
	let width = $state(0);
	let slot = $derived(width / runs.length);
	let selectedIndex = $derived(runs.findIndex((s) => s.id === selectedId));
	let labelStep = $derived(Math.ceil(52 / slot));
	let first = $derived(points[0].value);
	let last = $derived(points[points.length - 1].value);
</script>

<div class="min-w-0 lg:border-l lg:pl-5">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<div>
			<p class="text-sm font-semibold">{spec.label}</p>
			<p class="text-xs text-muted-foreground">{plural(runs.length, 'completed full scan')}</p>
		</div>
		<ToggleGroup.Root
			type="single"
			variant="outline"
			size="sm"
			value={dimension}
			onValueChange={(v) => v && (dimension = v as SurfaceDimension)}
			aria-label="Surface by run"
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
	</div>
	<div
		bind:clientWidth={width}
		class="relative mt-2 flex"
		role="group"
		aria-label="{spec.label} per completed full scan"
	>
		<div class="absolute inset-x-0 top-5 bottom-6 grid grid-rows-2 border-y opacity-50">
			<div class="border-b"></div>
		</div>
		{#each points as p, i (p.scan.id)}
			{@const active = p.scan.id === selectedId}
			{@const value =
				p.value === null ? 'No count available' : plural(p.value, spec.noun, spec.nounPlural)}
			{@const about = [value, p.scan.engine_name, formatShortDate(p.at), formatClock(p.at)].join(
				' · '
			)}
			<Hint text={about}>
				{#snippet child(props)}
					<a
						{...props}
						href={ROUTES.scanTab(p.scan.id, spec.tab, spec.rowView)}
						aria-label={about}
						class="group relative flex min-w-0 flex-1 flex-col items-center rounded-sm pt-5 text-2xs tabular-nums hover:text-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none {active
							? 'font-semibold text-foreground'
							: 'text-muted-foreground'}"
					>
						<span class="flex h-16 w-full items-end justify-center">
							<span
								class="relative w-2/3 max-w-8 rounded-t-sm transition-colors group-hover:bg-primary {active
									? 'bg-primary'
									: 'bg-muted-foreground/50'}"
								style:height={(100 * (p.value ?? 0)) / max + '%'}
							>
								{#if slot >= 40 || active || p.value === null}
									<span
										class="absolute bottom-full bg-card px-0.5 pb-1 {slot < 40 && active && i === 0
											? 'left-0'
											: slot < 40 && active && i === points.length - 1
												? 'right-0'
												: 'left-1/2 -translate-x-1/2'}"
										>{p.value === null ? '—' : compactCount(p.value, COMPACT_FROM_SHORT)}</span
									>
								{/if}
							</span>
						</span>
						<span
							class="flex h-6 items-end whitespace-nowrap {slot < 52 && i === 0
								? 'self-start'
								: slot < 52 && i === points.length - 1
									? 'self-end'
									: ''} {active ? 'border-b-2 border-primary' : ''}"
						>
							{#if (i - (selectedIndex >= 0 ? selectedIndex : points.length - 1)) % labelStep === 0}
								{runLabel(p.at, points[i - 1]?.at)}
							{/if}
						</span>
					</a>
				{/snippet}
			</Hint>
		{/each}
	</div>
	{#if first !== null && last !== null}
		<p class="mt-1 text-xs text-muted-foreground tabular-nums">
			{formatCount(first)} → {formatCount(last)} over {plural(points.length, 'run')}
		</p>
	{/if}
</div>
