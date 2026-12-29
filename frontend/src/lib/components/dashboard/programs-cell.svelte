<script lang="ts">
	import { Button } from '$lib/components/ui/button';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Bell from '@lucide/svelte/icons/bell';
	import { assetIcon, EVENT_TONE } from '$lib/config/bounty-programs';
	import { Capability } from '$lib/config/capabilities';
	import { ROUTES } from '$lib/config/routes';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
	import { BountyEventKind as Kind } from '$lib/types/bounty-program';
	import { windowDays, type DashboardWindow } from '$lib/types/dashboard';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import { isScoped } from '$lib/utilities/surface-scope';
	import { useScopedRoutes } from './scope-links';
	import Choices from './overview/choices.svelte';
	import type { WidgetHeading } from './overview/report';
	import type { usePrograms } from './overview/feeds.svelte';

	let {
		feed,
		period,
		heading,
		big,
		maximize,
		filter = $bindable('all')
	}: {
		feed: ReturnType<typeof usePrograms>;
		period: DashboardWindow;
		heading: WidgetHeading;
		big: boolean;
		maximize: () => void;
		filter: string;
	} = $props();

	const routes = useScopedRoutes();
	const scopeKinds: string[] = [
		Kind.ScopeAdded,
		Kind.ScopeRemoved,
		Kind.CameIntoScope,
		Kind.WentOutOfScope
	];
	const summary = $derived(feed.data?.summary);
	const counts = $derived(summary?.events_in_window ?? {});
	const changes = $derived(Object.values(counts).reduce((sum, n) => sum + n, 0));
	const scopeChanges = $derived(scopeKinds.reduce((sum, kind) => sum + (counts[kind] ?? 0), 0));
	const updates = $derived(feed.data?.updates ?? []);
	const visible = $derived(
		!big
			? updates.slice(0, 3)
			: updates.filter((e) => {
					switch (filter) {
						case 'scope':
							return scopeKinds.includes(e.kind);
						case 'programs':
							return e.kind === Kind.ProgramAdded;
						case 'action':
							return e.actionable;
						default:
							return true;
					}
				})
	);
	const watches = $derived(
		capabilitiesStore.has(Capability.PROGRAM_WATCHES) ? summary?.watches : null
	);
	const latest = $derived(watches?.latest_alert);
</script>

{@render heading(
	'All platforms · Last ' +
		windowDays(period) +
		' days' +
		(isScoped(routes.scope) ? ' · Target filters do not apply' : '')
)}
{#if feed.failed}
	<div class="between wrap px-5 pb-3 text-xs" role="status">
		{summary ? 'Refresh failed. Showing earlier updates.' : 'Could not load bug bounty updates.'}
		<Button variant="link" class="link" onclick={feed.retry}>Retry</Button>
	</div>
{/if}
{#if summary}
	<div class="programGrid" class:expanded={big}>
		<div class="totals">
			<div><strong>{formatCount(changes)}</strong>Updates</div>
			<div><strong>{formatCount(scopeChanges)}</strong>Scope changes</div>
			<div><strong>{formatCount(counts[Kind.ProgramAdded] ?? 0)}</strong>New programs</div>
		</div>
		<div class="updates">
			{#if big}
				<div class="between wrap px-3 pb-3">
					<h3>Latest {plural(updates.length, 'update')}</h3>
					<Choices
						label="Filter recent updates"
						value={filter}
						onSelect={(v) => (filter = v)}
						wrap
						items={[
							{ id: 'all', label: 'All' },
							{ id: 'scope', label: 'Scope changes' },
							{ id: 'programs', label: 'New programs' },
							{ id: 'action', label: 'Needs review' }
						]}
					/>
				</div>
			{/if}
			{#each visible as event (event.id)}
				{@const Icon = assetIcon(event.icon)}
				<a class="update" href={ROUTES.bountyHub(event.handle, event.platform)}>
					<Icon class={'size-4 shrink-0 ' + (EVENT_TONE[event.tone] ?? 'text-muted-foreground')} />
					<span class="program"
						><strong>{event.program_name}</strong><span
							>{bountyVocabulary.label(event.platform)}</span
						></span
					>
					<span class="change"
						><strong>{event.label}</strong>
						{#if event.asset_identifier}<span class="mono">{event.asset_identifier}</span>{/if}
						{#if event.detail && (big || !event.asset_identifier)}<span>{event.detail}</span>{/if}
					</span>
					<time datetime={event.created_at} title={formatDateTime(event.created_at)}
						>{relativeTime(event.created_at)}</time
					>
					<ChevronRight class="size-3.5 text-muted-foreground" />
				</a>
			{:else}
				<p class="empty">
					{updates.length
						? 'No matching updates in this preview'
						: 'No program updates in this period'}
				</p>
			{/each}
		</div>
	</div>
{:else if !feed.failed}
	<RowSkeleton rows={3} />
{/if}
<div class="foot between wrap">
	<div class="row wrap">
		{#if summary}
			<Button variant="link" size="sm" class="link" href={ROUTES.bountyHubTab('programs')}
				>{plural(summary.programs_total, 'program')}</Button
			>
		{/if}
		{#if watches}
			<Button variant="link" size="sm" class="link" href={ROUTES.bountyHubTab('watching')}
				><Bell />{plural(watches.total, 'watch', 'watches')}</Button
			>
		{/if}
		{#if latest}
			<a class="watch" href={ROUTES.bountyWatch(latest.watch_id)}
				>Latest alert · {latest.program_name} · {relativeTime(latest.at)}</a
			>
		{/if}
	</div>
	<div class="row wrap">
		{#if !big && updates.length > 3}<Button variant="link" size="sm" class="link" onclick={maximize}
				>Show more</Button
			>{/if}
		<Button variant="link" size="sm" class="link" href={ROUTES.bountyHubTab('updates')}
			>All updates <ArrowRight /></Button
		>
	</div>
</div>

<style>
	.programGrid {
		display: grid;
		grid-template-columns: minmax(300px, 1fr) minmax(0, 1.84fr);
		align-items: center;
		padding: 0 10px 12px;
	}
	.totals {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		padding: 10px;
		gap: 10px;
		color: var(--mut);
		font-size: var(--text-xs);
	}
	.totals strong {
		display: block;
		font-size: clamp(var(--text-lg), 1.7vw, var(--text-2xl));
		letter-spacing: -0.04em;
		color: var(--ink);
		font-weight: 600;
	}
	.updates {
		border-left: 1px solid var(--line);
		padding-left: 10px;
	}
	.updates .update {
		display: grid;
		width: 100%;
		grid-template-columns: 16px minmax(0, 1fr) minmax(0, 1.5fr) auto 14px;
		gap: 12px;
		padding: 9px 12px;
		border-radius: 8px;
		font-size: var(--text-xs);
		color: var(--mut);
		font-weight: 400;
	}
	.update:hover {
		background: var(--soft);
	}
	.update:hover strong,
	.watch:hover {
		color: var(--blue);
	}
	.program,
	.change {
		display: grid;
		min-width: 0;
		gap: 2px;
	}
	.update strong {
		color: var(--ink);
		font-size: var(--text-sm);
		font-weight: 550;
	}
	.program > *,
	.change > * {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.expanded {
		grid-template-columns: minmax(0, 1fr);
		gap: 14px;
	}
	.expanded .program > *,
	.expanded .change > * {
		white-space: normal;
		overflow-wrap: anywhere;
	}
	.expanded .updates {
		border: 0;
		padding: 0;
	}
	.watch {
		overflow-wrap: anywhere;
	}
	@media (max-width: 1050px) {
		.programGrid {
			grid-template-columns: minmax(0, 1fr);
			gap: 8px;
		}
		.updates {
			border-left: 0;
			padding: 0;
		}
	}
	@media (max-width: 640px) {
		.updates .update {
			grid-template-columns: 16px minmax(0, 1fr) auto 14px;
			gap: 6px;
		}
		.change {
			grid-area: 2/2/3/-1;
		}
		.change strong {
			font-size: var(--text-xs);
			color: var(--mid);
		}
	}
</style>
