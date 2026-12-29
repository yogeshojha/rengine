<script lang="ts" module>
	import { SurfaceDimension as Dim } from '$lib/config/surface';

	export const metricKeys = ['fresh', 'web', 'paths', 'scheduled'] as const;
	export type MetricKey = (typeof metricKeys)[number];
	export const metricLabels = {
		fresh: 'New findings',
		web: 'Web assets',
		paths: 'Endpoints',
		scheduled: 'Scheduled targets'
	};
	export const dimensions = {
		fresh: Dim.VULNERABILITIES,
		web: Dim.WEB_ASSETS,
		paths: Dim.ENDPOINTS,
		scheduled: null
	};
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import Globe from '@lucide/svelte/icons/globe';
	import ShieldAlert from '@lucide/svelte/icons/shield-alert';
	import Waypoints from '@lucide/svelte/icons/waypoints';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { ROUTES } from '$lib/config/routes';
	import { formatDay } from '$lib/utilities/dates';
	import { plural, cappedCount } from '$lib/utilities/strings';
	import { formatCount } from '$lib/utilities/numbers';
	import {
		windowDays,
		type DashboardOverview,
		type DashboardDay,
		type DashboardWindowCounts
	} from '$lib/types/dashboard';
	import { useScopedRoutes } from '../scope-links';
	import { spark } from './report';

	let {
		overview,
		daily,
		totals,
		baseline,
		loading,
		zoom,
		maximize,
		onDay,
		onReview
	}: {
		overview: DashboardOverview;
		daily: DashboardDay[];
		totals: DashboardWindowCounts | null;
		baseline: boolean;
		loading: boolean;
		zoom: Snippet<[MetricKey]>;
		maximize: (key: MetricKey) => void;
		onDay: (key: MetricKey, day: DashboardDay, dim: Dim) => void;
		onReview: () => void;
	} = $props();
	const routes = useScopedRoutes();
	const days = $derived(windowDays(overview.window));
	const fresh = (key: Dim) => totals?.new.find((n) => n.key === key);
	const V = Dim.VULNERABILITIES,
		W = Dim.WEB_ASSETS,
		E = Dim.ENDPOINTS;
	const measured = (key: Dim) => !!overview.surface.find((s) => s.key === key)?.covered_targets;
	const inventory = (key: Dim) => overview.surface.find((s) => s.key === key)?.value ?? 0;
	let n = $derived(overview.targets_total);
	let scheduled = $derived(overview.targets_monitored);
	let cards = $derived([
		{
			key: 'fresh' as const,
			icon: ShieldAlert,
			dim: dimensions.fresh,
			color: 'crit',
			value: totals ? cappedCount(fresh(V)?.count ?? 0, fresh(V)?.capped) : null
		},
		{
			key: 'web' as const,
			icon: Globe,
			dim: dimensions.web,
			color: 'sky',
			value: formatCount(inventory(W))
		},
		{
			key: 'paths' as const,
			icon: Waypoints,
			dim: dimensions.paths,
			color: 'mint',
			value: formatCount(inventory(E))
		},
		{
			key: 'scheduled' as const,
			icon: CalendarClock,
			dim: null,
			color: 'hi',
			value: formatCount(scheduled)
		}
	]);
	const help = $derived({
		fresh:
			'Open findings first seen in the last ' +
			days +
			' days. The trend includes findings that have since closed.',
		web: 'Current web assets. The trend counts new observations from completed assessments, including assets later retired.',
		paths: 'Current endpoints. Select a point to see the assessment day in UTC.',
		scheduled:
			'Targets with an active schedule. A recent assessment does not imply an active schedule.'
	});
	const graphId = $props.id();
	let preview = $state<{ key: MetricKey; index: number } | null>(null);

	function sparkIndex(event: MouseEvent) {
		const rect = (event.currentTarget as HTMLElement)
			.querySelector('svg.spark')
			?.getBoundingClientRect();
		if (
			!rect ||
			!daily.length ||
			event.clientX < rect.left ||
			event.clientX > rect.right ||
			event.clientY < rect.top ||
			event.clientY > rect.bottom
		)
			return -1;
		const ratio = ((100 * (event.clientX - rect.left)) / rect.width - 2) / 96;
		return Math.round(Math.max(0, Math.min(1, ratio)) * (daily.length - 1));
	}

	function scrub(event: PointerEvent, key: MetricKey) {
		const index = sparkIndex(event);
		if (index < 0) preview = null;
		else if (preview?.key !== key || preview.index !== index) preview = { key, index };
	}

	function previewDay(event: KeyboardEvent, key: MetricKey) {
		if (!daily.length || event.altKey || event.ctrlKey || event.metaKey) return;
		if (event.key === 'Escape') preview = null;
		if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
		event.preventDefault();
		const current = preview?.key === key ? preview.index : daily.length - 1;
		const next = current + (event.key === 'ArrowLeft' ? -1 : 1);
		preview = { key, index: Math.min(daily.length - 1, Math.max(0, next)) };
	}
</script>

{#if baseline}
	<div class="metrics snapshot">
		{#each [{ key: W, label: 'Web assets' }, { key: E, label: 'Endpoints' }, { key: V, label: 'Open findings' }] as m (m.key)}
			{@const metric = overview.surface.find((item) => item.key === m.key)}
			<a class="card metric" href={routes.rows(m.key, '')}>
				<span class="name">{m.label}</span>
				{#if metric?.covered_targets}
					<span class="value">{formatCount(metric.value)}</span>
					<span class="sub">{plural(metric.covered_targets, 'target')} assessed</span>
				{:else}<span class="value unknown">Not assessed</span><span class="sub"
						>Coverage unknown</span
					>{/if}
			</a>
		{/each}
		<a class="card metric" href={ROUTES.targets}
			><span class="name">Targets assessed</span>
			<span class="value">{overview.targets_assessed}<em> / {n}</em></span><span class="sub"
				>First assessment</span
			></a
		>
	</div>
{:else}
	<div class="metrics">
		{#each cards as m (m.key)}
			{@const Icon = m.icon}
			{@const dim = m.dim}
			{@const graph =
				dim && measured(dim) && daily.length ? spark(daily.map((d) => d.new[dim] ?? 0)) : null}
			{@const cursor = preview?.key === m.key ? preview.index : -1}
			{@const point = graph?.points[cursor]}
			{@const fill = graphId + m.key}
			<Card.Root class="metricWrap card gap-0 py-0 shadow-none">
				<Hint text={help[m.key]}
					>{#snippet child(props)}<button
							{...props}
							class="metric"
							onpointerdown={(e) => dim && scrub(e, m.key)}
							onpointermove={(e) => dim && scrub(e, m.key)}
							onpointerleave={() => (preview = null)}
							onkeydown={(e) => dim && previewDay(e, m.key)}
							onblur={() => (preview = null)}
							onclick={(event) => {
								// A tap can leave the sparkline before the browser dispatches click.
								const index = event.detail ? sparkIndex(event) : cursor;
								preview = null;
								if (dim && daily[index]) {
									onDay(m.key, daily[index], dim);
									return;
								}
								maximize(m.key);
							}}
						>
							<span class="name row"><Icon class="i" />{metricLabels[m.key]}</span>
							<span
								class="value"
								class:unknown={(!!dim && !measured(dim)) || (!loading && m.value === null)}
								>{dim && !measured(dim)
									? 'Not assessed'
									: (m.value ?? (loading ? '…' : 'Unavailable'))}{#if !dim}<em>
										/ {n}</em
									>{/if}</span
							>
							<span class="sub" aria-live="polite">
								{#if dim && !measured(dim)}Coverage unknown{:else if dim && point}{formatDay(
										daily[cursor].date
									)} ·
									<span class={m.color}>{formatCount(daily[cursor].new[dim] ?? 0)} new</span>
								{:else if !dim}<span class:hi={scheduled < n} class:mint={scheduled === n}
										>{scheduled === n ? 'All scheduled' : n - scheduled + ' unscheduled'}</span
									>
								{:else if !totals}{loading ? 'Loading…' : 'Counts unavailable'}
								{:else if dim === V}<span class="crit"
										>{totals.findings.critical ?? 0} critical</span
									>
									in {days} days
								{:else}<span class={m.color}
										>+{cappedCount(fresh(dim)?.count ?? 0, fresh(dim)?.capped)} new</span
									>{dim === W
										? ' · ' + (overview.retired_in_window[W] ?? 0) + ' retired'
										: ' in ' + days + ' days'}{/if}
							</span>
							{#if graph}
								{@const path = graph.path}
								<svg
									viewBox="0 0 100 44"
									preserveAspectRatio="none"
									aria-hidden="true"
									class={'spark ' + m.color}
								>
									<defs
										><linearGradient id={fill} x1="0" x2="0" y1="0" y2="1"
											><stop stop-color="currentColor" stop-opacity=".24" /><stop
												offset="1"
												stop-color="currentColor"
												stop-opacity="0"
											/></linearGradient
										></defs
									>
									<path d={path + 'L98 44H2Z'} fill={'url(#' + fill + ')'} /><path
										d={path}
										stroke="currentColor"
										fill="none"
										stroke-linecap="round"
										stroke-width="1.8"
										vector-effect="non-scaling-stroke"
									/>
									{#if point}
										<path
											d={'M' + point[0] + ' 0V44'}
											stroke="currentColor"
											opacity=".45"
											vector-effect="non-scaling-stroke"
										/>
										<circle
											cx={point[0]}
											cy={point[1]}
											r="3.5"
											fill="currentColor"
											stroke="var(--card)"
											vector-effect="non-scaling-stroke"
										/>
									{/if}
								</svg>
							{:else if !dim}
								<span class="spark strip" aria-hidden="true"
									>{#each Array(Math.min(n, 25)) as _, i (i)}<i
											class:on={i < Math.round((scheduled / n) * Math.min(n, 25))}
										></i>{/each}</span
								>
							{/if}
						</button>{/snippet}</Hint
				>
				{@render zoom(m.key)}
				{#if dim}
					<Button
						variant="ghost"
						size="sm"
						class="metricAction"
						href={routes.rows(dim, dim === V ? (fresh(dim)?.query ?? '') : '')}
					>
						{dim === V
							? fresh(dim)
								? 'View new findings'
								: 'View findings'
							: dim === W
								? 'View web assets'
								: 'View endpoints'}
						<ArrowRight class="i sm" />
					</Button>
				{:else}
					<Button variant="ghost" size="sm" class="metricAction" onclick={() => onReview()}
						>{scheduled < n ? 'See unscheduled' : 'Review targets'}<ArrowRight
							class="i sm"
						/></Button
					>
				{/if}
			</Card.Root>
		{/each}
	</div>
{/if}
