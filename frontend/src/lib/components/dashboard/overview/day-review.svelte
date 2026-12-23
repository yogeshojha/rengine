<script lang="ts">
	import { toast } from 'svelte-sonner';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Copy from '@lucide/svelte/icons/copy';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as Dialog from '$lib/components/ui/dialog';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { describeRun, evidenceLink, label, topics, type Topic } from '$lib/utilities/briefing';
	import { formatDay } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import type { DashboardOverview } from '$lib/types/dashboard';
	import Choices from './choices.svelte';

	let {
		overview,
		preferred,
		date = $bindable(null)
	}: { overview: DashboardOverview; preferred: Topic | null; date: string | null } = $props();
	let picked = $state<Topic | null>(null);
	const index = $derived(overview.daily.findIndex((d) => d.date === date));
	const day = $derived(overview.daily[index]);
	const briefing = $derived(overview.briefing.find((d) => d.date === date));
	const available = $derived(topics.filter((t) => briefing?.[t].count));
	const active = $derived(available.find((t) => t === (picked ?? preferred)) ?? available[0]);
	const group = $derived(active && briefing?.[active]);
	const names = $derived(new Map(overview.targets.map((t) => [t.id, t.value])));
	const previous = $derived(overview.daily.slice(0, index).findLast((d) => d.runs > 0));
	const stats = $derived(
		day
			? [
					{
						title: 'New findings',
						value: day.new[Dim.VULNERABILITIES] ?? 0,
						note: (day.findings.critical ?? 0) + ' critical'
					},
					{
						title: 'New web assets',
						value: day.new[Dim.WEB_ASSETS] ?? 0,
						note: (day.retired[Dim.WEB_ASSETS] ?? 0) + ' retired'
					},
					{
						title: 'New endpoints',
						value: day.new[Dim.ENDPOINTS] ?? 0,
						note: (day.retired[Dim.ENDPOINTS] ?? 0) + ' retired'
					},
					{ title: 'Scan activity', value: day.runs, note: day.failed + ' failed' }
				]
			: []
	);
	function step(by: number) {
		const next = overview.daily[index + by];
		if (next) date = next.date;
	}
	function navigate(e: KeyboardEvent) {
		if (
			e.defaultPrevented ||
			(e.target instanceof Element && e.target.closest('[data-slot=toggle-group]'))
		)
			return;
		if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
		if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
			e.stopPropagation();
			e.preventDefault();
			step(e.key === 'ArrowLeft' ? -1 : 1);
		}
	}
	async function copy() {
		const text = [
			date + ' UTC · ' + plural(overview.targets_total, 'target') + ' in scope',
			'Scans started on this date',
			...stats.map((s) => s.title + ' ' + s.value + ' · ' + s.note),
			...available.map((t) => label(t, briefing?.[t].count ?? 0) + ' in scans ending on this date')
		];
		if (await writeClipboard(text.join('\n'))) toast.success('Daily summary copied');
		else toast.error('Could not copy daily summary');
	}
</script>

<Dialog.Root
	open={!!day}
	onOpenChange={(v) => {
		if (!v) {
			date = null;
			picked = null;
		}
	}}
>
	<Dialog.Content size="lg" class="asm inspectDialog dayReview" onkeydown={navigate}>
		{#if day}
			<div class="inspectHead">
				<Dialog.Title aria-live="polite"
					>{formatDay(day.date, true)}, {day.date.slice(0, 4)}</Dialog.Title
				>
				<Dialog.Description class="sub"
					>Daily changes in UTC · {plural(overview.targets_total, 'target')} in scope</Dialog.Description
				>
			</div>
			<ScrollArea class="reviewScroll">
				<h3>Scans started on this day</h3>
				<div class="dayNumbers">
					{#each stats as stat (stat.title)}
						<div>
							<span class="sub">{stat.title}</span><strong>{stat.value}</strong><span class="sub"
								>{stat.note}</span
							>
						</div>
					{/each}
				</div>
				{#if briefing && group}
					<h3>Evidence from scans ending this day</h3>
					<Choices
						label="Evidence type"
						value={active}
						onSelect={(v) => (picked = v)}
						wrap
						items={available.map((id) => ({ id, label: label(id, briefing?.[id].count ?? 0) }))}
					/>
					<div class="sub" aria-live="polite">
						{group.runs > group.examples.length
							? 'Latest ' + group.examples.length + ' of '
							: ''}{plural(group.runs, 'run')} · {plural(group.targets, 'target')}
					</div>
					{#each group.examples as run (run.scan_id)}
						<a class="dayEvidence" href={evidenceLink(active, run)}>
							<strong class="mono">{names.get(run.target_id) ?? 'Assessment'}</strong>
							<span>{describeRun(active, run)}</span>
							<time class="sub" datetime={run.at}
								>{new Date(run.at).toISOString().slice(11, 16)} UTC</time
							>
							<ArrowRight class="i sm" />
						</a>
					{/each}
				{:else}
					<div class="empty">
						{!briefing
							? 'No evidence summary for this date'
							: briefing.runs
								? 'No new critical findings, web assets or coverage gaps in runs ending this day.'
								: 'No scans finished on this day.'}
						{#if previous && !briefing?.runs}<Button
								variant="link"
								size="sm"
								class="link"
								onclick={() => (date = previous.date)}
								>View {formatDay(previous.date)} activity <ArrowRight class="i sm" /></Button
							>{/if}
					</div>
				{/if}
			</ScrollArea>
			<div class="inspectFoot between wrap">
				<div class="row">
					<Button
						variant="outline"
						class="btn"
						aria-label="Previous day"
						disabled={index <= 0}
						onclick={() => step(-1)}><ChevronLeft class="i sm" /></Button
					>
					<Button
						variant="outline"
						class="btn"
						aria-label="Next day"
						disabled={index === overview.daily.length - 1}
						onclick={() => step(1)}><ChevronRight class="i sm" /></Button
					>
					{#if index !== overview.daily.length - 1}<Button
							variant="link"
							size="sm"
							class="link"
							onclick={() => (date = overview.daily.at(-1)?.date ?? null)}>Today</Button
						>{/if}
				</div>
				<Button variant="link" size="sm" class="link" onclick={copy}
					><Copy class="i sm" />Copy summary</Button
				>
			</div>
		{/if}
	</Dialog.Content>
</Dialog.Root>
