<script lang="ts" module>
	import { formatCount } from '$lib/utilities/numbers';
	export interface DailySeries {
		key: string;
		label: string;
		color: string;
	}
	export interface DailyPoint {
		date: string;
		[key: string]: number | string;
	}
</script>

<script lang="ts">
	import { BarChart, Bars } from 'layerchart';
	import * as Chart from '$lib/components/ui/chart';
	import { formatDay } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { countTicks } from '$lib/utilities/ticks';

	interface Props {
		data: DailyPoint[];
		series: DailySeries[];
		height?: number;
		empty?: string;
	}

	let { data, series, height = 150, empty }: Props = $props();

	let top = $derived(
		Math.max(0, ...data.map((d) => series.reduce((n, s) => n + (Number(d[s.key]) || 0), 0)))
	);

	let config = $derived(
		Object.fromEntries(
			series.map((s) => [s.key, { label: s.label, color: s.color }])
		) satisfies Chart.ChartConfig
	);
	let every = $derived(
		height < 100 ? Math.max(1, data.length - 1) : data.length <= 7 ? 1 : data.length <= 14 ? 2 : 5
	);
	let ticks = $derived(
		data.map((d) => d.date).filter((_, i) => (data.length - 1 - i) % every === 0)
	);
	const fmtValue = (v: unknown) => (typeof v === 'number' ? formatCount(v) : String(v ?? ''));
	let summary = $derived(
		`${series.map((s) => `${s.label} ${formatCount(data.reduce((n, d) => n + (Number(d[s.key]) || 0), 0))}`).join(', ')} in ${plural(data.length, 'day')}`
	);
</script>

{#if empty && top === 0}
	<span class="text-sm text-muted-foreground">{empty}</span>
{:else}
	<Chart.Container
		{config}
		role="img"
		aria-label={summary}
		class="aspect-auto w-full [&_.lc-highlight-rect]:fill-muted/40"
		style="height:{height}px"
	>
		<BarChart
			{data}
			x="date"
			{series}
			seriesLayout="stack"
			yDomain={[0, Math.max(1, top)]}
			bandPadding={0.5}
			stackPadding={2}
			axis={true}
			grid={{ x: false, y: true }}
			rule={false}
			padding={{ top: 6, left: 34, right: 8, bottom: 22 }}
			props={{
				bars: { rounded: 'top', radius: 2, strokeWidth: 0 },
				xAxis: { ticks, tickLength: 0, format: (v: string) => formatDay(v) },
				yAxis: { ticks: countTicks(top), tickLength: 0, format: 'metric' },
				grid: { class: 'stroke-border/60' },
				highlight: { area: true, bar: false }
			}}
		>
			<!-- a zero bar draws a sliver -->
			{#snippet marks({ context, visibleSeries, getBarsProps })}
				{#each visibleSeries as s, i (s.key)}
					<Bars
						{...getBarsProps(s, i)}
						data={context.data.filter((d: DailyPoint) => Number(d[s.key]) > 0)}
					/>
				{/each}
			{/snippet}
			{#snippet tooltip()}
				<Chart.Tooltip class="min-w-[10rem]" labelFormatter={(v: string) => formatDay(v, true)}>
					{#snippet formatter({ value, name, item })}
						<span class="flex flex-1 items-center justify-between gap-4">
							<span class="flex items-center gap-1.5 text-muted-foreground">
								<span class="size-2.5 rounded-[2px]" style="background:{item.color}"></span>
								{name}
							</span>
							<span class="font-mono font-medium tabular-nums">{fmtValue(value)}</span>
						</span>
					{/snippet}
				</Chart.Tooltip>
			{/snippet}
		</BarChart>
	</Chart.Container>
{/if}
