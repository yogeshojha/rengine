<script lang="ts">
	import { tick, type Snippet } from 'svelte';
	import { registerCommands } from '$lib/components/layout/palette/context.svelte';
	import { dashboardCommands } from './palette';
	import Freshness from './freshness.svelte';
	import SavedViews from './saved-views.svelte';
	import { returnFocus } from './focus';
	import { isScoped } from '$lib/utilities/surface-scope';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import CalendarDays from '@lucide/svelte/icons/calendar-days';
	import Download from '@lucide/svelte/icons/download';
	import Maximize2 from '@lucide/svelte/icons/maximize-2';
	import Minimize2 from '@lucide/svelte/icons/minimize-2';
	import ListChecks from '@lucide/svelte/icons/list-checks';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import { Button } from '$lib/components/ui/button';
	import Hint from '$lib/components/hint.svelte';
	import * as Card from '$lib/components/ui/card';
	import * as Select from '$lib/components/ui/select';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as Dialog from '$lib/components/ui/dialog';
	import { dashboardStore as store } from '$lib/stores/dashboard.svelte';
	import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { ROUTES } from '$lib/config/routes';
	import {
		bucketsSince,
		DASHBOARD_WINDOWS,
		windowDays,
		type DashboardDay,
		type DashboardOverview
	} from '$lib/types/dashboard';
	import type { TargetScope } from '$lib/utilities/surface-scope';
	import { plural } from '$lib/utilities/strings';
	import { formatDay } from '$lib/utilities/dates';
	import type { Topic } from '$lib/utilities/briefing';
	import { OVERVIEW_ROWS } from '$lib/config/dashboard-widgets';
	import Choices from './choices.svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import ScopeBar from '../scope-bar.svelte';
	import Filters from './filters.svelte';
	import { useScopedRoutes } from '../scope-links';
	import DayReview from './day-review.svelte';
	import TargetReview from './target-review.svelte';
	import CustomizePopover from '../customize-popover.svelte';
	import Metrics, { dimensions, metricKeys, metricLabels, type MetricKey } from './metrics.svelte';
	import Review from './review.svelte';
	import { useQueue } from './queue.svelte';
	import Targets from './targets.svelte';
	import { defaultView } from './target-view';
	import Geography from './geography.svelte';
	import Distribution from './distribution.svelte';
	import Trend from './trend.svelte';
	import { needsReview, chartView, targetRows, exportReport, changeSeries } from './report';
	import Briefing from '../briefing.svelte';
	import { useBriefing } from './briefing.svelte';
	import Shortcuts from './shortcuts.svelte';
	import Activity from '../activity-cell.svelte';
	import Inventory from '../inventory-cell.svelte';
	import Programs from '../programs-cell.svelte';
	import { useActivity, usePrograms } from './feeds.svelte';
	import Monitoring from '../monitoring-cell.svelte';
	import Deadlines from '../deadlines-cell.svelte';
	import Discovery from '../discovery-cell.svelte';
	import Remediation from '../remediation-cell.svelte';
	import { useRemediation } from './remediation.svelte';

	import './shell.css';
	import './overview.css';
	import './interactions.css';
	import './inspection.css';

	let {
		overview,
		projectSlug,
		projectId,
		baseline = false,
		onScope
	}: {
		overview: DashboardOverview;
		projectSlug: string;
		projectId: string;
		baseline?: boolean;
		onScope: (s: TargetScope) => void;
	} = $props();
	const routes = useScopedRoutes();
	const narrow = new MediaQuery('(max-width: 740px)');
	const show = (k: string) => {
		if (!dashboardLayout.visible(k)) return false;
		if (!baseline) return true;
		// A first observation is inventory. Comparisons require another assessment.
		switch (k) {
			case 'remediation':
			case 'changes':
				return false;
			case 'board':
				return overview.risk.queue.some(needsReview);
			case 'distribution':
				return overview.risk.total > 0;
			case 'geo':
				return entries.length > 0;
			case 'surface-risk':
				return overview.targets_total > 1;
			case 'discovery':
				return !!store.discovery?.untracked;
			case 'deadlines':
				return !!(overview.certs.deadlines_total || overview.expiring_total);
			default:
				return true;
		}
	};
	const V = Dim.VULNERABILITIES,
		W = Dim.WEB_ASSETS,
		E = Dim.ENDPOINTS;
	const labels = {
		...metricLabels,
		board: 'Review queue',
		activity: 'Activity',
		inventory: 'Asset inventory',
		programs: 'Bug bounty updates',
		geo: 'IP geography',
		changes: 'Surface changes',
		distribution: 'Open findings',
		'surface-risk': 'Targets by open findings',
		briefing: 'Daily briefing',
		remediation: 'Remediation progress',
		monitoring: 'Monitoring health',
		deadlines: 'Upcoming expirations',
		discovery: 'Asset discovery inbox'
	};
	type Key = keyof typeof labels;
	const briefing = useBriefing(
		() => overview,
		() => projectId
	);
	let targetView = $state({ ...defaultView });
	let healthFilter = $state('all');
	let activityFilter = $state('all');
	let programFilter = $state('all');
	const context = () => ({ projectId, overview });
	const activity = useActivity(context);
	const programs = usePrograms(context);
	const history = useRemediation(
		() => overview,
		() => projectId,
		() => show('remediation')
	);
	let entries = $derived(
		(store.ipFacets?.country ?? [])
			.map((d) => ({ code: d.value, n: d.count }))
			.filter((d) => d.n > 0)
			.sort((a, b) => b.n - a.n)
	);
	let n = $derived(overview.targets_total);
	let keys = $derived<Key[]>(
		!n
			? show('programs')
				? ['programs']
				: []
			: [
					...(show('briefing') ? ['briefing' as const] : []),
					...(show('metrics') && !baseline ? metricKeys : []),
					...OVERVIEW_ROWS.flat().filter(show)
				]
	);
	let selected = $state<Key | null>(null);
	let open = $state(false);
	let dialog = $state<HTMLDivElement | null>(null);
	let restore = $state<HTMLButtonElement | null>(null);
	let paused = $state(false);
	let world = { lon: -44, lat: 29 };
	const queue = useQueue(
		() => projectId,
		() => overview.risk
	);
	let dimension = $state<Dim>(W);
	let charts = $state<Record<string, ReturnType<typeof chartView>>>({
		fresh: chartView(),
		web: chartView(),
		paths: chartView(),
		[W]: chartView(),
		[E]: chartView(),
		remediation: chartView()
	});
	let review = $state<ReturnType<typeof TargetReview>>();
	let boards = $state<{ card?: ReturnType<typeof Review>; expanded?: ReturnType<typeof Review> }>(
		{}
	);
	let day = $state<string | null>(null);
	let coverage = $state('all');
	let restoreFocus: ReturnType<typeof returnFocus> | undefined;
	let restoreDay: ReturnType<typeof returnFocus> | undefined;
	const maximize = (k: Key) => {
		if (!open) restoreFocus = returnFocus();
		if (k === 'briefing') briefing.select(briefing.position, briefing.active);
		selected = k;
		open = true;
	};
	let customize = $state<ReturnType<typeof CustomizePopover>>();
	let viewsMenu = $state<ReturnType<typeof SavedViews>>();
	registerCommands(() =>
		dashboardCommands({
			overview,
			briefing,
			queue,
			visible: show,
			maximize,
			review: (filter) => review?.show(null, filter),
			clear: () => onScope({}),
			save: () => viewsMenu?.save(),
			customize: () => customize?.show(),
			reset: () => customize?.reset(),
			download: () => exportReport(overview, rows)
		})
	);
	function step(n: number) {
		if (!selected || !keys.length) return;
		const index = keys.indexOf(selected);
		maximize(
			keys[index < 0 ? (n > 0 ? 0 : keys.length - 1) : (index + n + keys.length) % keys.length]
		);
	}
	function navigate(e: KeyboardEvent) {
		if (
			!open ||
			e.altKey ||
			e.metaKey ||
			e.ctrlKey ||
			e.shiftKey ||
			day ||
			e.defaultPrevented ||
			!(e.target instanceof Element) ||
			e.target.closest(
				'select,input,[data-slot=toggle-group],[data-slot=select-trigger],[data-slot=select-content],.inspectDialog,[role=slider],canvas,[data-slot=sheet-content],[data-slot=popover-content]'
			)
		)
			return;
		if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
			e.preventDefault();
			step(e.key === 'ArrowRight' ? 1 : -1);
		}
	}
	let days = $derived(windowDays(overview.window));
	let daily = $derived(bucketsSince(overview.daily, overview.since));
	let totals = $derived(store.windowCounts?.window === overview.window ? store.windowCounts : null);
	const fresh = (key: Dim) => totals?.new.find((n) => n.key === key);
	let scheduled = $derived(overview.targets_monitored);
	let rows = $derived(targetRows(overview, store.surfaceRisk));
	let date = $derived(
		new Date(overview.generated_at).toLocaleDateString('en-US', {
			month: 'short',
			day: 'numeric',
			year: 'numeric',
			timeZone: 'UTC'
		})
	);
	const dimFor = (key: Key) =>
		key === 'changes' ? dimension : key in dimensions ? dimensions[key as MetricKey] : null;
	let preferred = $state<Topic | null>(null);
	function details(d: DashboardDay, dim?: Dim) {
		restoreDay = returnFocus();
		preferred = dim === W ? 'web_assets' : dim === V ? 'critical' : dim ? null : 'coverage';
		day = d.date;
	}
	const itemLabel = (key: Dim) => (key === V ? 'findings' : key === W ? 'web assets' : 'endpoints');
	let root = $state<HTMLElement>();
	const viewport = () => root?.closest<HTMLElement>('[data-slot=scroll-area-viewport]');
	export function capture() {
		return {
			projectId,
			top: viewport()?.scrollTop ?? 0,
			widget: open ? selected : null,
			widgetTop: dialog?.querySelector('[data-slot=scroll-area-viewport]')?.scrollTop ?? 0,
			dimension,
			healthFilter,
			activityFilter,
			programFilter,
			coverage,
			targetView: $state.snapshot(targetView),
			target: review?.capture(),
			day,
			preferred,
			briefDate: briefing.day?.date,
			topic: briefing.active,
			tab: queue.tab,
			queueDepth: queue.total,
			finding: (open && selected === 'board' ? boards.expanded : boards.card)?.capture(),
			period: overview.window
		};
	}
	export async function resume(state: ReturnType<typeof capture>) {
		if (state.projectId !== projectId) return;
		store.setWindow(state.period);
		dimension = state.dimension;
		healthFilter = state.healthFilter;
		activityFilter = state.activityFilter ?? 'all';
		programFilter = state.programFilter ?? 'all';
		coverage = state.coverage;
		targetView = state.targetView;
		await tick();
		queue.tab = state.tab === 'reviewed' ? 'reviewed' : 'pending';
		briefing.select(
			briefing.days.findIndex((d) => d.date === state.briefDate),
			state.topic
		);
		if (state.widget && keys.includes(state.widget)) maximize(state.widget);
		if (state.widget === 'board' || state.finding || state.queueDepth > overview.risk.queue.length)
			await queue.restore(state.queueDepth);
		await tick();
		viewport()?.scrollTo({ top: state.top });
		dialog?.querySelector('[data-slot=scroll-area-viewport]')?.scrollTo({ top: state.widgetTop });
		preferred = state.preferred;
		day = state.day;
		if (state.finding) {
			const board = state.widget === 'board' ? boards.expanded : boards.card;
			await board?.resume(state.finding);
		}
		if (state.target) review?.resume(state.target);
	}
</script>

<svelte:window onkeydown={navigate} />

{#snippet download()}<Hint text="Export target summary as CSV"
		>{#snippet child(props)}<Button
				{...props}
				variant="outline"
				class="btn exportButton"
				aria-label="Export"
				disabled={!store.surfaceRisk || !n}
				onclick={() => exportReport(overview, rows)}><Download class="i" /></Button
			>{/snippet}</Hint
	>
{/snippet}
{#snippet period()}
	<Select.Root
		type="single"
		value={store.window}
		onValueChange={(key) => {
			const period = DASHBOARD_WINDOWS.find((w) => w.key === key);
			if (period) store.setWindow(period.key);
		}}
	>
		<Select.Trigger class="period btn" aria-label="Time window"
			><CalendarDays class="i" />Last {windowDays(store.window)} days</Select.Trigger
		>
		<Select.Content>
			{#each DASHBOARD_WINDOWS as w (w.key)}<Select.Item value={w.key} label={'Last ' + w.words}
					>Last {w.words}</Select.Item
				>{/each}
		</Select.Content>
	</Select.Root>
{/snippet}
{#snippet zoom(k: Key, big = false)}
	{#if !big}<Hint text={'Expand ' + labels[k]}
			>{#snippet child(props)}<Button
					{...props}
					variant="ghost"
					size="icon-sm"
					class="ico mag"
					aria-label={'Maximize ' + labels[k]}
					onclick={() => maximize(k)}><Maximize2 class="i sm" /></Button
				>{/snippet}</Hint
		>{/if}
{/snippet}
{#snippet widget(k: Key, big: boolean)}
	{#snippet expand()}{@render zoom(k, big)}{/snippet}
	{#snippet heading(description: string, tools?: Snippet)}
		<div class="cap between">
			<div>
				<h2><button onclick={() => maximize(k)}>{labels[k]}</button></h2>
				<span class="sub">{description}</span>
			</div>
			<div class="row magtools">{@render tools?.()}{@render expand()}</div>
		</div>
	{/snippet}
	{@const dim = dimFor(k)}
	<Card.Root class={['card block gap-0 py-0 shadow-none', k, big && 'big']} data-widget={k}>
		{#if k === 'board'}
			<Review
				bind:this={boards[big ? 'expanded' : 'card']}
				risk={overview.risk}
				inspect={(id) => review?.show(id)}
				{big}
				{expand}
				maximize={() => maximize(k)}
				{queue}
			/>
		{:else if k === 'geo'}
			<Geography
				{entries}
				{big}
				{expand}
				maximize={() => maximize(k)}
				bind:paused
				view={world}
				hidden={!big && open}
				loading={store.extrasLoading && !store.ipFacets}
				failed={store.failedSlices.includes('ipFacets')}
			/>
		{:else if k === 'distribution'}
			<Distribution
				risk={overview.risk}
				{days}
				fresh={baseline ? undefined : fresh(V)}
				{expand}
				maximize={() => maximize(k)}
			/>
		{:else if k === 'surface-risk'}
			<Targets
				bind:view={targetView}
				{rows}
				{days}
				{big}
				{expand}
				loading={!store.surfaceRisk && store.extrasLoading}
				failed={!store.surfaceRisk && !store.extrasLoading}
				maximize={() => maximize(k)}
				monitor={() => maximize('scheduled')}
				inspect={(id) => review?.show(id)}
			/>
		{:else if k === 'briefing'}
			<Briefing
				{briefing}
				{overview}
				{big}
				{expand}
				maximize={() => maximize(k)}
				finish={() => (open = false)}
			/>
		{:else if k === 'remediation'}
			<Remediation
				bind:view={charts.remediation}
				{overview}
				{big}
				{heading}
				{history}
				maximize={() => maximize(k)}
			/>
		{:else if k === 'activity'}
			<Activity
				{overview}
				{projectId}
				{big}
				{heading}
				feed={activity}
				bind:filter={activityFilter}
				maximize={() => maximize(k)}
			/>
		{:else if k === 'inventory'}
			<Inventory
				{overview}
				{totals}
				{big}
				{heading}
				maximize={() => maximize(k)}
				onTargets={() => review?.show()}
			/>
		{:else if k === 'programs'}
			<Programs
				feed={programs}
				period={overview.window}
				{big}
				{heading}
				bind:filter={programFilter}
				maximize={() => maximize(k)}
			/>
		{:else if k === 'monitoring'}
			<Monitoring
				{overview}
				{big}
				{heading}
				bind:filter={healthFilter}
				maximize={() => maximize(k)}
				onDay={details}
			/>
		{:else if k === 'discovery'}
			<Discovery {overview} {big} {heading} discovery={store.discovery} />
		{:else if k === 'deadlines'}
			<Deadlines {overview} {big} {heading} maximize={() => maximize(k)} />
		{:else if k === 'scheduled'}
			<div class="cap between">
				<div>
					<h2>Scheduled targets</h2>
					<span class="sub">{scheduled} of {n} scheduled</span>
				</div>
				<Choices
					label="Schedule status"
					value={coverage}
					onSelect={(v) => (coverage = v)}
					items={[
						{ id: 'all', label: 'All' },
						{ id: 'scheduled', label: 'Scheduled' },
						{ id: 'unscheduled', label: 'Unscheduled' }
					]}
				/>
			</div>
			{#each overview.targets.filter((t) => coverage === 'all' || t.monitored === (coverage === 'scheduled')) as t (t.id)}
				<a class="scheduleRow between" href={ROUTES.target(t.id)}
					><span class="mono">{t.value}</span><span class:mint={t.monitored} class:hi={!t.monitored}
						>{t.monitored ? 'Scheduled' : 'Unscheduled'}</span
					></a
				>
			{:else}<div class="empty">No matching targets</div>{/each}
			<div class="foot between">
				{plural(n - scheduled, 'unscheduled target')}<Button
					variant="link"
					size="sm"
					class="link"
					href={ROUTES.schedules}>Manage schedules <ArrowRight /></Button
				>
			</div>
		{:else if dim}
			<div class="cap between">
				<h2><button onclick={() => maximize(k)}>{labels[k]}</button></h2>
				<div class="row magtools">
					{#if k === 'changes'}<Choices
							label="Surface dimension"
							value={dimension}
							onSelect={(v) => (dimension = v)}
							items={[
								{ id: W, label: 'Web assets' },
								{ id: E, label: 'Endpoints' }
							]}
						/>{/if}
					{@render expand()}
				</div>
			</div>
			{#key dim}<Trend
					bind:view={charts[k === 'changes' ? dimension : k]}
					days={daily}
					series={changeSeries(daily, dim)}
					expanded={big}
					onDay={(i) => details(daily[i], dim)}
				/>{/key}
			<div class="foot between">
				<span>{formatDay(overview.since.slice(0, 10))} to {date}</span>
				{#if big}<Button
						variant="link"
						size="sm"
						class="link"
						href={routes.rows(dim, fresh(dim)?.query ?? '')}
						>View {itemLabel(dim)} <ArrowRight /></Button
					>
				{:else}<span class="scrubHelp">Select a day · UTC</span><Button
						variant="link"
						size="sm"
						class="link"
						onclick={() => maximize(k)}>Daily changes <ArrowRight /></Button
					>{/if}
			</div>
		{/if}
	</Card.Root>
{/snippet}

<div class="asm" bind:this={root}>
	<div class="title between wrap">
		<div>
			<div class="row titleTools">
				<h1>Attack surface</h1>
				<div class="dashboardTools">
					<Hint text="Refresh"
						>{#snippet child(props)}<Button
								{...props}
								variant="ghost"
								size="icon-sm"
								aria-label="Refresh"
								disabled={store.loading}
								onclick={() => store.refresh()}
								><RefreshCw class="size-3.5 {store.loading ? 'animate-spin' : ''}" /></Button
							>{/snippet}</Hint
					>
					{#if narrow.current}{@render download()}{/if}<CustomizePopover
						bind:this={customize}
					/><SavedViews bind:this={viewsMenu} {projectId} {onScope} />
				</div>
			</div>
			<span class="sublabel"
				><Freshness at={overview.generated_at} /><span class="slash">/</span>{plural(n, 'target')} in
				scope{isScoped(store.scope) ? ' · Filtered' : ''}</span
			>
		</div>
		<div class="actions">
			<Filters
				narrow={narrow.current}
				{projectSlug}
				scope={store.scope}
				known={overview.targets}
				onChange={onScope}
			/>
			{@render period()}
			{#if !narrow.current}{@render download()}{/if}
			{#if n}<Button
					variant="default"
					class="btn primary reviewButton"
					onclick={() => review?.show()}
					aria-haspopup="dialog"
					aria-label="Review targets"
					><ListChecks class="i" />Review<span class="targetWord">targets</span></Button
				>{/if}
		</div>
	</div>
	{#if narrow.current && isScoped(store.scope)}<ScopeBar
			summaryOnly
			{projectSlug}
			scope={store.scope}
			known={overview.targets}
			onChange={onScope}
		/>{/if}
	<Shortcuts {maximize} {keys} />
	{#if !n}
		<div class="card empty">
			<h2>No matching targets</h2>
			<Button variant="link" size="sm" class="link" onclick={() => onScope({})}
				>Clear filters</Button
			>
		</div>
		{#if show('programs')}
			<div class="mt-4">{@render widget('programs', false)}</div>
		{/if}
	{:else}
		{#if show('briefing')}{@render widget('briefing', false)}{/if}
		{#if show('metrics')}
			<Metrics
				{overview}
				{baseline}
				{daily}
				{totals}
				loading={store.windowLoading}
				{maximize}
				{zoom}
				onDay={(key, d, dim) => {
					charts[key].date = d.date;
					details(d, dim);
				}}
				onReview={() => review?.show(null, scheduled < n ? 'unscheduled' : 'all')}
			/>
		{/if}
		{#if !keys.length && !(baseline && show('metrics'))}<div class="card empty">
				<h2>All widgets hidden</h2>
				<Button variant="link" size="sm" class="link" onclick={() => dashboardLayout.reset()}
					>Restore default layout</Button
				>
			</div>{/if}
		<div class="overviewGrid">
			{#each OVERVIEW_ROWS as pair (pair[0])}
				{#if pair.some(show)}
					<div class="pair" class:single={pair.length === 1 || !pair.every(show)}>
						{#each pair as k (k)}{#if show(k)}{@render widget(k, false)}{/if}{/each}
					</div>
				{/if}
			{/each}
		</div>
	{/if}
</div>

<Dialog.Root bind:open>
	<Dialog.Content
		size="full"
		class="asm focusView"
		bind:ref={dialog}
		onCloseAutoFocus={(e) => restoreFocus?.(e)}
		showCloseButton={false}
		onOpenAutoFocus={(event) => {
			event.preventDefault();
			const initial = selected === 'geo' ? dialog?.querySelector('canvas') : restore;
			(initial ?? restore)?.focus({ preventScroll: true });
		}}
	>
		{#if selected}
			<div class="focusHeader between">
				<div>
					<Dialog.Title aria-live="polite">{labels[selected]}</Dialog.Title><Dialog.Description
						class="sub"
						>{selected === 'programs' ? 'All platforms' : plural(n, 'target') + ' in scope'} · {selected ===
						'briefing'
							? 'Daily totals in UTC'
							: date}</Dialog.Description
					>
				</div>
				<div class="row">
					{#if dimFor(selected) || ['remediation', 'programs', 'activity', 'inventory'].includes(selected)}{@render period()}{/if}
					<Button
						variant="ghost"
						size="icon-sm"
						class="ico mag"
						bind:ref={restore}
						aria-label="Restore dashboard"
						onclick={() => (open = false)}><Minimize2 class="i" /></Button
					>
				</div>
			</div>
			{#key selected}<ScrollArea class="min-h-0">{@render widget(selected, true)}</ScrollArea>{/key}
			<div class="focusFoot between">
				<div class="row">
					<Button
						variant="ghost"
						size="icon-sm"
						class="ico mag"
						aria-label="Previous widget"
						onclick={() => step(-1)}><ChevronLeft class="i" /></Button
					>
					<span class="sub"
						>{keys.includes(selected)
							? keys.indexOf(selected) + 1 + ' / ' + keys.length
							: labels[selected]}</span
					>
					<Button
						variant="ghost"
						size="icon-sm"
						class="ico mag"
						aria-label="Next widget"
						onclick={() => step(1)}><ChevronRight class="i" /></Button
					>
				</div>
				<span class="sub"
					>{selected === 'geo' ? 'Drag or use arrow keys to rotate' : 'Esc to return'}</span
				>
			</div>
		{/if}
	</Dialog.Content>
</Dialog.Root>
<TargetReview
	bind:this={review}
	{rows}
	{overview}
	loading={store.extrasLoading && !store.surfaceRisk}
	onFocus={(id) => {
		open = false;
		onScope({ targetIds: [id] });
	}}
/>
<DayReview onReturn={(e) => restoreDay?.(e)} {overview} {preferred} bind:date={day} />
