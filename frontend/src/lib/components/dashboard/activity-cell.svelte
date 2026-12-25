<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import { safeHref } from '$lib/utilities/links';
	import { ActivityKind } from '$lib/config/dashboard';
	import { ROUTES } from '$lib/config/routes';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { windowDays, type DashboardOverview } from '$lib/types/dashboard';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import Choices from './overview/choices.svelte';
	import type { WidgetHeading } from './overview/report';
	import type { useActivity } from './overview/feeds.svelte';
	import { timeline } from './overview/timeline';

	let {
		overview,
		projectId,
		feed,
		heading,
		big,
		maximize,
		filter = $bindable('all')
	}: {
		overview: DashboardOverview;
		projectId: string;
		feed: ReturnType<typeof useActivity>;
		heading: WidgetHeading;
		big: boolean;
		maximize: () => void;
		filter: string;
	} = $props();

	const stream = $derived(
		timeline(
			projectId,
			overview.targets,
			liveScans.open,
			(id) => liveScans.runFor(id)?.stage?.title,
			feed.data?.events ?? []
		)
	);
	const days = $derived(windowDays(overview.window));
	const choices = [
		{ id: 'all', label: 'All' },
		{ id: 'open', label: 'In progress' },
		{ id: 'scans', label: 'Scan history' },
		{ id: 'updates', label: 'Updates' }
	];
	const current = $derived(
		big ? stream.current : stream.current.slice(0, stream.recent.length ? 2 : 5)
	);
	const recent = $derived(
		big
			? stream.recent.filter(
					(e) =>
						filter === 'all' ||
						(filter === 'scans' ? e.kind === ActivityKind.Run : e.kind !== ActivityKind.Run)
				)
			: stream.recent.slice(0, 5 - current.length)
	);
</script>

{@render heading('In progress and recent events · Last ' + days + ' days')}
{#if big}
	<div class="px-5 pb-4">
		<Choices
			label="Activity type"
			items={choices}
			value={filter}
			onSelect={(v) => (filter = v)}
			wrap
		/>
	</div>
{/if}
{#snippet group(label: string, items: typeof current | typeof recent)}
	{#if big && items.length}<h3 class="px-5 pt-2">{label}</h3>{/if}
	<ol aria-label={label}>
		{#each items as event, i (i)}
			<li data-tone={event.tone}>
				<svelte:element this={event.href ? 'a' : 'div'} href={safeHref(event.href)} class="event">
					<span class="summary">
						<span class="subject">{event.title}</span>
						<span class="description"
							><span>{event.label}</span>{event.detail ? ' · ' + event.detail : ''}</span
						>
					</span>
					<time datetime={event.at} title={formatDateTime(event.at)}
						>{big ? formatDateTime(event.at) : relativeTime(event.at)}</time
					>
					{#if event.href}<ChevronRight class="size-3.5 shrink-0 text-muted-foreground" />{/if}
				</svelte:element>
			</li>
		{/each}
	</ol>
{/snippet}

<div class="timeline" class:expanded={big}>
	{#if !big || filter === 'all' || filter === 'open'}
		{@render group('In progress', current)}
	{/if}
	{#if big && filter === 'open'}
		{#if !current.length}<p class="empty">No scans in progress</p>{/if}
	{:else}
		{#if feed.failed}
			<div class="between wrap px-5 py-2 text-xs" role="status">
				{feed.data
					? 'Activity refresh failed. Showing earlier events.'
					: 'Could not load recent activity.'}
				<Button variant="link" class="link" onclick={feed.retry}>Retry</Button>
			</div>
		{:else if !feed.data}
			<RowSkeleton rows={3} avatar={null} />
		{/if}
		{@render group('Recent activity', recent)}
		{#if feed.data && !recent.length && (!current.length || (big && filter !== 'all'))}
			<p class="empty">
				{big && filter !== 'all'
					? 'No matching recent events'
					: 'No activity in the last ' + days + ' days'}
			</p>
		{/if}
	{/if}
</div>
<div class="foot between wrap">
	{#if big}
		<span>{plural(stream.recent.length, 'recent event')}</span>
		<Button variant="link" size="sm" class="link" href={ROUTES.scans}
			>All scans <ArrowRight /></Button
		>
	{:else}
		<span
			>{stream.current.length
				? plural(stream.current.length, 'open scan')
				: 'No scans in progress'}</span
		>
		<Button variant="link" size="sm" class="link" onclick={maximize}
			>View timeline <ArrowRight /></Button
		>
	{/if}
</div>

<style>
	.timeline {
		padding: 0 10px 8px;
	}
	li {
		position: relative;
		--tone: var(--mut);
	}
	li[data-tone='hot'] {
		--tone: var(--hi);
	}
	li[data-tone='new'] {
		--tone: var(--sky);
	}
	li[data-tone='running'] {
		--tone: var(--mint);
	}
	li[data-tone='paused'] {
		--tone: var(--med);
	}
	li:not(:last-child)::before {
		content: '';
		position: absolute;
		top: 50%;
		left: 15px;
		width: 1px;
		height: 100%;
		background: var(--line);
		pointer-events: none;
	}
	.timeline .event {
		display: flex;
		align-items: center;
		gap: 10px;
		border-radius: 8px;
		width: 100%;
		padding: 8px 10px 8px 12px;
		font-size: var(--text-sm);
	}
	.timeline a.event:hover {
		background: var(--soft);
		color: var(--blue);
	}
	.event::before {
		content: '';
		width: 7px;
		height: 7px;
		background: var(--tone);
		border-radius: 50%;
		flex: none;
		position: relative;
		box-shadow: 0 0 0 4px var(--card);
	}
	[data-tone='running'] .event::before {
		box-shadow: 0 0 0 4px color-mix(in oklab, var(--mint) 14%, var(--card));
	}
	.summary {
		display: grid;
		gap: 2px;
		min-width: 0;
		flex: 1;
	}
	.subject {
		font-weight: 550;
	}
	.summary > span {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.description,
	time {
		font-size: var(--text-xs);
		font-weight: 400;
		color: var(--mut);
	}
	[data-tone='running'] .description span,
	[data-tone='hot'] .description span {
		color: var(--tone);
	}
	.expanded .summary > span {
		white-space: normal;
		overflow-wrap: anywhere;
	}
	.expanded .event {
		padding-block: 13px;
	}
	@media (max-width: 640px) {
		.expanded .event {
			flex-wrap: wrap;
		}
		.expanded .summary {
			flex-basis: 75%;
		}
		.expanded time {
			order: 1;
			width: 100%;
			margin-left: 17px;
		}
	}
</style>
