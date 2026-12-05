<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import Stat from '$lib/components/stat.svelte';
	import { untrack } from 'svelte';
	import Cell from './cell.svelte';
	import DailyBars, { type DailyPoint } from './daily-bars.svelte';
	import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
	import { ROUTES } from '$lib/config/routes';
	import { PROGRAM_EVENT_FILL } from '$lib/config/dashboard';
	import { bucketsSince, type DashboardPrograms, type DashboardWindow } from '$lib/types/dashboard';

	interface Props {
		programs: DashboardPrograms;
		window: DashboardWindow;
		class?: string;
	}

	let { programs, window, class: className = '' }: Props = $props();

	$effect(() => {
		untrack(() => bountyVocabulary.load());
	});

	const KINDS = Object.keys(PROGRAM_EVENT_FILL);
	let recent = $derived(bucketsSince(programs.events_daily, programs.since));
	let data = $derived<DailyPoint[]>(
		recent.map((d) => ({
			date: d.date,
			...Object.fromEntries(KINDS.map((k) => [k, d.kinds[k] ?? 0]))
		}))
	);
	let totals = $derived(
		KINDS.map((k) => ({
			key: k,
			label: bountyVocabulary.eventLabel(k),
			color: PROGRAM_EVENT_FILL[k],
			count: programs.events_in_window[k] ?? 0
		}))
	);
	let series = $derived(
		totals.filter((t) => t.count > 0).map((t) => ({ key: t.key, label: t.label, color: t.color }))
	);
	let inWindow = $derived(Object.values(programs.events_in_window).reduce((a, b) => a + b, 0));
	let platforms = $derived(
		Object.entries(programs.by_platform)
			.sort((a, b) => b[1] - a[1])
			.map(([key, n]) => `${bountyVocabulary.label(key)} ${formatCount(n)}`)
			.join(' · ')
	);
</script>

<Cell
	id="programs"
	projectWide
	description="Programs and scope changes per day"
	href={ROUTES.bountyHubTab('updates')}
	hrefLabel={plural(programs.programs_total, 'program')}
	class={className}
>
	<div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
		{#each totals as t (t.key)}
			<Stat boxed size="sm" label={t.label} value={t.count} numberClass="mt-auto" dot={t.color} />
		{/each}
	</div>
	{#if inWindow > 0}
		{#key window}
			<DailyBars {data} {series} height={130} />
		{/key}
	{/if}
	{#snippet footer()}
		<span>{platforms}</span>
	{/snippet}
</Cell>
