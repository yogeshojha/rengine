<script lang="ts">
	import Crosshair from '@lucide/svelte/icons/crosshair';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { formatDay } from '$lib/utilities/dates';
	import { safeHref } from '$lib/utilities/links';
	import { plural } from '$lib/utilities/strings';
	import { windowDays, type DashboardOverview } from '$lib/types/dashboard';
	import type { useRemediation } from './overview/remediation.svelte';
	import ScopePicker from './scope-picker.svelte';
	import Trend from './overview/trend.svelte';
	import type { ChartView, WidgetHeading } from './overview/report';

	let {
		view = $bindable(),
		overview,
		big,
		heading,
		maximize,
		history
	}: {
		view: ChartView;
		overview: DashboardOverview;
		big: boolean;
		heading: WidgetHeading;
		maximize: () => void;
		history: ReturnType<typeof useRemediation>;
	} = $props();
	let summary = $derived(history.summary);
	let selectedDate = $derived(
		summary?.data.find((d) => d.date === view.date)?.date ?? summary?.data.at(-1)?.date
	);
</script>

{#snippet tools()}
	{#if history.target}
		<ScopePicker
			label="Target"
			icon={Crosshair}
			items={history.targets.map((t) => ({ id: t.id, label: t.value }))}
			selected={[history.target.id]}
			labelOf={() => history.target?.value ?? ''}
			onChange={(ids) => history.select(ids[0] ?? '')}
		/>
	{/if}
{/snippet}
{@render heading('By target · Last ' + windowDays(overview.window) + ' days', tools)}
{#if !history.target}
	<div class="empty">No completed runs</div>
{:else if history.failed}
	<div class="empty">
		<span>{history.error ?? 'History unavailable'}</span><Button
			variant="link"
			size="sm"
			class="link"
			onclick={history.retry}>Retry</Button
		>
	</div>
{:else if summary}
	{#if summary.runs}
		<Trend
			bind:view
			days={summary.data}
			expanded={big}
			onDay={big ? undefined : maximize}
			series={[
				{ name: 'Opened', color: 'var(--sky)', values: summary.data.map((d) => d.opened) },
				{ name: 'Verified fixes', color: 'var(--mint)', values: summary.data.map((d) => d.fixed) },
				{ name: 'Reopened', color: 'var(--hi)', values: summary.data.map((d) => d.regressed) }
			]}
		/>
		{#if big}
			<div class="dailyTable">
				<div class="historyRow mut">
					<span>Date</span><span>Opened</span><span>Verified fixes</span><span>Reopened</span>
				</div>
				{#each summary.data.toReversed() as d (d.date)}
					<button
						type="button"
						class="historyRow"
						aria-pressed={d.date === selectedDate}
						onclick={() => (view = { ...view, date: d.date })}
					>
						<span>{formatDay(d.date)}</span><span>{d.opened}</span><span>{d.fixed}</span><span
							>{d.regressed}</span
						>
					</button>
				{/each}
			</div>
		{/if}
	{:else}<div class="empty">No runs in this period</div>{/if}
{:else}<Skeleton class="mx-5 mb-5 h-44" />{/if}
<div class="foot between wrap">
	{#if summary}
		<span
			>{summary.partial ? 'Partial history · ' : ''}{summary.meanDays === null
				? 'No verified fixes'
				: 'Average fix time ' + summary.meanDays.toFixed(1) + 'd'}</span
		>
		<span
			>{history.age != null
				? 'Oldest critical · ' + (history.age === 0 ? 'under 1d' : history.age + 'd')
				: plural(summary.runs, 'run')}</span
		>
	{:else}<span>Finding history</span>{/if}
	{#if history.link}<Button variant="link" size="sm" class="link" href={safeHref(history.link)}
			>Timeline <ArrowRight /></Button
		>{/if}
</div>
