<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { Button } from '$lib/components/ui/button';
	import ScanStatusBadge from '$lib/components/scan-status-badge.svelte';
	import Hint from '$lib/components/hint.svelte';
	import { ROUTES } from '$lib/config/routes';
	import { STALE_DAYS } from '$lib/config/dashboard';
	import { formatDay, relativeTime } from '$lib/utilities/dates';
	import { percentLabel, plural } from '$lib/utilities/strings';
	import { freshness } from '$lib/utilities/dashboard-summary';
	import { windowDays, type DashboardDay, type DashboardOverview } from '$lib/types/dashboard';
	import { isScoped } from '$lib/utilities/surface-scope';
	import Choices from './overview/choices.svelte';
	import type { WidgetHeading } from './overview/report';
	import { useScopedRoutes } from './scope-links';

	let {
		overview,
		big,
		heading,
		maximize,
		onDay,
		filter = $bindable('all')
	}: {
		overview: DashboardOverview;
		big: boolean;
		heading: WidgetHeading;
		maximize: () => void;
		onDay: (day: DashboardDay) => void;
		filter: string;
	} = $props();
	const routes = useScopedRoutes();
	const groups = [
		{ id: 'completed', label: 'Completed', fill: 'mint' },
		{ id: 'incomplete', label: 'Incomplete or failed', fill: 'sky' },
		{ id: 'stale', label: 'Stale', fill: 'hi' },
		{ id: 'never', label: 'Never scanned', fill: 'mut' }
	];

	let targets = $derived(
		overview.targets.map((t) => ({ ...t, group: freshness(t, Date.parse(overview.generated_at)) }))
	);
	let bands = $derived(
		groups.map((g) => ({ ...g, n: targets.filter((t) => t.group === g.id).length }))
	);
	let count = $derived(targets.length);
	let shown = $derived(
		targets.filter(
			(t) => filter === 'all' || (filter === 'unscheduled' ? !t.monitored : t.group === filter)
		)
	);
	let daily = $derived(overview.daily.slice(-STALE_DAYS));
	let peak = $derived(Math.max(1, ...daily.map((d) => d.runs)));
	function inspect(id: string) {
		filter = id;
		if (!big) maximize();
	}
</script>

{@render heading('Latest run per target · ' + STALE_DAYS + ' days')}
<div class="healthBody">
	<div class="coverageSummary">
		<button onclick={() => inspect('completed')}>
			<span>Recent coverage</span>
			<b class="healthPercent">{percentLabel((100 * bands[0].n) / count)}</b>
			<span class="sub">{bands[0].n} of {count} completed</span>
		</button>
		<button onclick={() => inspect('unscheduled')}>
			<span>Scheduled</span>
			<b class="healthPercent">{percentLabel((100 * overview.targets_monitored) / count)}</b>
			<span class="sub">{overview.targets_monitored} of {count} targets</span>
		</button>
	</div>
	<div class="stack">
		{#each bands.filter((g) => g.n) as g (g.id)}<i class={g.fill} style:flex={g.n}></i>{/each}
	</div>
	{#if !big}
		{#each bands as g (g.id)}
			<button class="healthLine between" disabled={!g.n} onclick={() => inspect(g.id)}>
				<span class="row"><i class={'dot ' + g.fill}></i>{g.label}</span><b>{g.n}</b>
			</button>
		{/each}
	{/if}
	<div class="runStrip">
		{#each daily as day (day.date)}
			{@const summary =
				formatDay(day.date) + ', ' + plural(day.runs, 'run') + ', ' + day.failed + ' failed'}
			<Hint text={summary}>
				{#snippet child(props)}
					<button
						{...props}
						aria-label={summary}
						onclick={() => onDay(day)}
						style:background-color={day.runs
							? 'color-mix(in srgb,var(--' +
								(day.failed ? 'crit' : 'sky') +
								') ' +
								(30 + (day.runs / peak) * 65) +
								'%,var(--line))'
							: 'var(--line)'}
					></button>
				{/snippet}
			</Hint>
		{/each}
	</div>
	{#if daily.length}
		<div class="between small mut">
			<span>{formatDay(daily[0].date)}</span><span
				>{plural(
					daily.reduce((n, d) => n + d.runs, 0),
					'run'
				)}</span
			><span>{formatDay(daily[daily.length - 1].date)}</span>
		</div>
	{/if}
</div>
{#if big}
	<Choices
		label="Monitoring health"
		value={filter}
		onSelect={inspect}
		wrap
		items={[{ id: 'all', label: 'All' }, ...groups, { id: 'unscheduled', label: 'Unscheduled' }]}
	/>
	{#each shown as t (t.id)}
		<a class="detailRow" href={ROUTES.scansForTarget(t.id)}>
			<span
				><strong class="mono">{t.value}</strong><span class="sub"
					>{(t.monitored ? 'Scheduled' : 'Unscheduled') +
						(t.group === 'stale'
							? ' · Over ' + STALE_DAYS + ' days old'
							: t.group === 'never'
								? ' · No baseline'
								: t.group === 'incomplete'
									? ' · Coverage unconfirmed'
									: '')}</span
				></span
			>
			<time class="mut">{t.last_at ? relativeTime(t.last_at) : 'Never'}</time>
			{#if t.last_status}<ScanStatusBadge status={t.last_status} />{/if}
		</a>
	{:else}<div class="empty">No targets in this group</div>{/each}
{/if}
<div class="foot between">
	<button onclick={() => inspect('unscheduled')}
		>{count - overview.targets_monitored} unscheduled</button
	>
	<Button
		variant="link"
		size="sm"
		class="link"
		href={ROUTES.scansWhere({
			status: 'failed',
			range: overview.window,
			target: isScoped(routes.scope) ? overview.targets.map((t) => t.id) : []
		})}
		>{overview.failed_in_window} failed in {windowDays(overview.window)} days <ArrowRight /></Button
	>
</div>
