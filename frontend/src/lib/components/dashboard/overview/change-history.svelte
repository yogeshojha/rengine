<script lang="ts">
	import { registerCommands } from '$lib/components/layout/palette/context.svelte';
	import History from '@lucide/svelte/icons/history';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as Dialog from '$lib/components/ui/dialog';
	import { dashboardApi } from '$lib/api/dashboard';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import type { BriefingDay, DashboardOverview } from '$lib/types/dashboard';
	import { formatDay } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { label, topics, type Topic } from '$lib/utilities/briefing';
	import { useScopedRoutes } from '../scope-links';
	import type { useBriefing } from './briefing.svelte';
	import { previousWeeks, visitRange } from './changes';
	import Evidence from './evidence.svelte';
	import Choices from './choices.svelte';

	let {
		briefing,
		overview,
		names,
		maximize
	}: {
		briefing: ReturnType<typeof useBriefing>;
		overview: DashboardOverview;
		names: Map<string, string>;
		maximize: () => void;
	} = $props();
	const routes = useScopedRoutes();
	let open = $state(false);
	let mode = $state<'visit' | 'history'>('history');
	let since = $state.raw<BriefingDay | null>(null);
	let failed = $state(false);
	let retry = $state(0);
	let selected = $state<Topic | null>(null);
	// Keep an open comparison on the time range the user selected.
	let comparison = $state.raw<ReturnType<typeof visitRange>>(null);
	const range = $derived(
		open ? comparison : visitRange(briefing.previous, briefing.days[0].date, overview.generated_at)
	);
	const weeks = $derived(previousWeeks(briefing.days));
	const items = $derived(topics.filter((t) => since?.[t].count));
	const active = $derived(selected && items.includes(selected) ? selected : items[0]);
	const titles = ['New critical findings', 'Coverage gaps', 'New web assets'];
	const history = $derived(
		briefing.days.map((d, i) => ({ d, i, available: topics.filter((t) => d[t].count) })).reverse()
	);
	const timestamp = (stamp: string) =>
		formatDay(stamp.slice(0, 10)) + ' ' + stamp.slice(11, 16) + ' UTC';
	$effect(() => {
		if (!open || mode !== 'visit' || !range) return;
		const project = projectsStore.activeProject;
		if (!project) return;
		void retry;
		let cancelled = false;
		failed = false;
		since = null;
		dashboardApi
			.evidence(project.id, routes.scope, range.start, range.end)
			.then((data) => {
				if (!cancelled) since = data;
			})
			.catch(() => {
				if (!cancelled) failed = true;
			});
		return () => {
			cancelled = true;
		};
	});
	function show(next: 'visit' | 'history') {
		selected = null;
		comparison = range;
		mode = next;
		open = true;
	}
	registerCommands(() => [
		{
			id: 'dashboard:history',
			label: 'Change history',
			keywords: 'daily changes dates compare weeks',
			icon: History,
			group: 'page',
			suggest: 0,
			run: () => show('history')
		},
		...(range && range.start !== range.end
			? [
					{
						id: 'dashboard:visit',
						label: 'Since last visit',
						keywords: 'changes since last time',
						icon: History,
						group: 'page' as const,
						suggest: 45,
						hint: timestamp(range.start),
						run: () => show('visit')
					}
				]
			: [])
	]);
	function pick(i: number) {
		briefing.select(i);
		open = false;
		maximize();
	}
</script>

<Button
	size="sm"
	variant="ghost"
	class="link historyButton"
	aria-label="Change history"
	onclick={() => show(range ? 'visit' : 'history')}
	><History class="i sm" /><span>{range ? 'Since last visit' : 'History'}</span></Button
>
<Dialog.Root bind:open>
	<Dialog.Content size="lg" class="asm inspectDialog dayReview">
		<div class="inspectHead">
			<Dialog.Title>Change history</Dialog.Title>
			<Dialog.Description class="sub"
				>{plural(overview.targets_total, 'target')} in scope · Assessment completion times in UTC</Dialog.Description
			>
		</div>
		<ScrollArea class="reviewScroll min-h-0">
			<Choices
				label="Compare changes"
				value={mode}
				onSelect={(v) => (mode = v)}
				items={[
					{ id: 'visit', label: 'Since last visit' },
					{ id: 'history', label: 'Daily history' }
				]}
			/>
			{#if mode === 'visit'}
				{#if !range}<p class="sub">
						Your next visit to this scope in this browser will show changes since today.
					</p>
				{:else}
					<p class="sub">
						{timestamp(range.start)} to {timestamp(range.end)}{range.clipped
							? ' · Limited to available history'
							: ''}
					</p>
					{#if failed}<p role="alert">
							Could not load changes. <Button variant="link" onclick={() => retry++}>Retry</Button>
						</p>
					{:else if !since}<p role="status" class="sub">Checking completed activity…</p>
					{:else if !since.runs}<p class="my-4 text-sm">
							No assessments finished during this period.
						</p>
					{:else if !active}<p class="my-4 text-sm">
							No new critical findings, coverage gaps or web assets across {plural(
								since.runs,
								'assessment'
							)}.
						</p>
					{:else}
						<Choices
							label="Change type"
							value={active}
							wrap
							items={items.map((t) => ({ id: t, label: label(t, since?.[t].count ?? 0) }))}
							onSelect={(v) => (selected = v)}
						/>
						{#key active + range.end}<Evidence
								group={since[active]}
								topic={active}
								{names}
								start={range.start}
								end={range.end}
								acrossDays
							/>{/key}
					{/if}
				{/if}
			{:else}
				{#if weeks}
					<h3>Last two full weeks</h3>
					<div class="weekComparison">
						<span></span>
						{#each [weeks.prior, weeks.recent] as week (week.start)}
							<span>{formatDay(week.start)} to {formatDay(week.end)}</span>
						{/each}
						{#each titles as name, i (name)}
							<span>{name}</span>
							{#each [weeks.prior, weeks.recent] as w (w.start)}
								<strong>{w.runs ? w.counts[i] : 'No activity'}</strong>
							{/each}
						{/each}
						<span>Assessments finished</span><strong>{weeks.prior.runs}</strong><strong
							>{weeks.recent.runs}</strong
						>
					</div>
				{/if}
				<h3>Daily briefing history</h3>
				{#each history as { d, i, available } (d.date)}
					{@const unread = available.filter((t) => !briefing.seen(t, d)).length}
					<button class="historyRow" onclick={() => pick(i)}>
						<strong>{formatDay(d.date)}</strong>
						<span
							>{available.map((t) => label(t, d[t].count)).join(' · ') ||
								(d.runs ? 'No briefing changes' : 'No assessments finished')}</span
						>
						<span class="sub">{unread ? unread + ' unread' : available.length ? 'Read' : ''}</span>
						<ChevronRight class="i sm" />
					</button>
				{/each}
			{/if}
		</ScrollArea>
		<div class="inspectFoot">
			<span class="sub">Read progress is private to this browser.</span>
		</div>
	</Dialog.Content>
</Dialog.Root>
