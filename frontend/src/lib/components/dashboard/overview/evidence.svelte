<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { Button } from '$lib/components/ui/button';
	import { dashboardApi } from '$lib/api/dashboard';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import type { BriefingGroup } from '$lib/types/dashboard';
	import { describeRun, evidenceLink, type Topic } from '$lib/utilities/briefing';
	import { plural } from '$lib/utilities/strings';
	import { formatDay } from '$lib/utilities/dates';
	import { useScopedRoutes } from '../scope-links';

	let {
		group,
		topic,
		names,
		start,
		end,
		acrossDays = false
	}: {
		group: BriefingGroup;
		topic: Topic;
		names: Map<string, string>;
		start: string;
		end: string;
		acrossDays?: boolean;
	} = $props();
	const routes = useScopedRoutes();
	let loaded = $state.raw<BriefingGroup | null>(null);
	let busy = $state(false);
	let error = $state('');
	const current = $derived(loaded ?? group);
	async function load() {
		const project = projectsStore.activeProject;
		if (!project || busy) return;
		busy = true;
		error = '';
		try {
			const offset = loaded?.examples.length ?? 0;
			const result = await dashboardApi.evidence(project.id, routes.scope, start, end, offset);
			const next = result[topic];
			const examples = [...(loaded?.examples ?? []), ...next.examples];
			if (
				next.runs !== group.runs ||
				next.count !== group.count ||
				!next.examples.length ||
				new Set(examples.map((e) => e.scan_id)).size !== examples.length
			) {
				error = 'The evidence changed. Refresh the dashboard before continuing.';
				return;
			}
			loaded = { ...next, examples };
		} catch {
			error = 'Could not load the evidence. Try again.';
		} finally {
			busy = false;
		}
	}
</script>

<div class="between wrap">
	<span class="sub" aria-live="polite"
		>{current.examples.length < current.runs ? current.examples.length + ' of ' : ''}{plural(
			current.runs,
			'assessment'
		)} · {plural(current.targets, 'target')}</span
	>
	{#if !loaded && group.runs > group.examples.length}<Button
			variant="link"
			size="sm"
			class="link"
			disabled={busy}
			onclick={load}>{busy ? 'Loading…' : 'View all ' + group.runs}</Button
		>{/if}
</div>
{#each current.examples as run (run.scan_id)}
	<a class="dayEvidence" href={evidenceLink(topic, run)}>
		<strong class="mono">{names.get(run.target_id) ?? 'Assessment'}</strong>
		<span>{describeRun(topic, run)}</span>
		<time class="sub" datetime={run.at}
			>{acrossDays ? formatDay(run.at.slice(0, 10)) + ' ' : ''}{run.at.slice(11, 16)} UTC</time
		><ArrowRight class="i sm" />
	</a>
{/each}
{#if loaded && loaded.examples.length < current.runs}
	<Button class="link" size="sm" variant="link" disabled={busy} onclick={load}
		>{busy
			? 'Loading…'
			: 'Load more · ' + (current.runs - current.examples.length) + ' remaining'}</Button
	>
{/if}
{#if error}<p role="alert" class="text-sm text-destructive">{error}</p>{/if}
