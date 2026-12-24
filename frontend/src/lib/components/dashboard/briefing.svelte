<script lang="ts">
	import type { Snippet } from 'svelte';
	import { toast } from 'svelte-sonner';
	import Sunrise from '@lucide/svelte/icons/sunrise';
	import Check from '@lucide/svelte/icons/check';
	import CheckCheck from '@lucide/svelte/icons/check-check';
	import ShieldAlert from '@lucide/svelte/icons/shield-alert';
	import CircleAlert from '@lucide/svelte/icons/circle-alert';
	import Globe from '@lucide/svelte/icons/globe';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronUp from '@lucide/svelte/icons/chevron-up';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Copy from '@lucide/svelte/icons/copy';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { formatDay } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { label, story, topics } from '$lib/utilities/briefing';
	import type { DashboardOverview } from '$lib/types/dashboard';
	import type { useBriefing } from './overview/briefing.svelte';
	import './overview/briefing.css';
	import Evidence from './overview/evidence.svelte';
	import ChangeHistory from './overview/change-history.svelte';
	import { dayRange } from './overview/changes';

	let {
		briefing: b,
		overview,
		big,
		expand,
		maximize,
		finish
	}: {
		briefing: ReturnType<typeof useBriefing>;
		overview: DashboardOverview;
		big: boolean;
		expand: Snippet;
		maximize: () => void;
		finish: () => void;
	} = $props();

	const meta = {
		critical: { icon: ShieldAlert, short: 'Critical', tone: 'var(--crit)' },
		coverage: { icon: CircleAlert, short: 'Gaps', tone: 'var(--hi)' },
		web_assets: { icon: Globe, short: 'Assets', tone: 'var(--blue)' }
	};
	const day = $derived(b.day);
	const active = $derived(b.active);
	const names = $derived(new Map(overview.targets.map((t) => [t.id, t.value])));
	const collapsed = $derived(!big && b.collapsed);
	const start = $derived(Math.max(0, Math.min(b.position - 3, b.days.length - 7)));
	const week = $derived(b.days.slice(start, start + 7));
	const peak = $derived(Math.max(1, ...week.map((d) => d[active]?.count ?? 0)));
	const read = $derived(b.items.length - b.remaining);
	const latest = $derived(b.position === b.days.length - 1);
	const previous = $derived(
		b.days
			.slice(0, b.position)
			.findLastIndex((d) => d.critical.count || d.coverage.count || d.web_assets.count)
	);
	const previousTopic = $derived(
		previous < 0
			? undefined
			: topics.find((t) => b.days[previous][t].count && !b.seen(t, b.days[previous]))
	);
	const time = (stamp: string) => new Date(stamp).toISOString().slice(11, 16) + ' UTC';
	function move(e: KeyboardEvent) {
		if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
		e.preventDefault();
		b.select(b.position + (e.key === 'ArrowRight' ? 1 : -1));
	}
	async function copy() {
		const lines = b.items.map((topic) => {
			const text = story(day, topic, names);
			return [label(topic, day[topic].count), text.title, text.body].join('\n');
		});
		const ok = await writeClipboard(
			['Daily briefing · ' + day.date + ' UTC', ...lines].join('\n\n')
		);
		if (ok) toast.success('Briefing copied');
		else toast.error('Could not copy briefing');
	}
</script>

{#if day}
	<div class="brTop" class:compact={collapsed || (!active && !big)}>
		{#if !big}
			<h2>
				<button
					class="brName"
					aria-expanded={!collapsed}
					onclick={() => b.collapse(!collapsed)}
					disabled={!active}
				>
					{#if active && !b.remaining}<CheckCheck class="i done" />{:else}<Sunrise
							class="i"
						/>{/if}Daily briefing</button
				>
			</h2>
		{/if}
		<div class="row brDates">
			<Button
				variant="ghost"
				size="icon-sm"
				class="ico"
				aria-label="Previous day"
				disabled={!b.position}
				onclick={() => b.select(b.position - 1)}
				onkeydown={move}><ChevronLeft class="i sm" /></Button
			>
			<span aria-live="polite">{formatDay(day.date)}, {day.date.slice(0, 4)}</span>
			<Button
				variant="ghost"
				size="icon-sm"
				class="ico"
				aria-label="Next day"
				disabled={latest}
				onclick={() => b.select(b.position + 1)}
				onkeydown={move}><ChevronRight class="i sm" /></Button
			>
			{#if !latest}<Button
					variant="link"
					size="sm"
					class="link"
					onclick={() => b.select(b.days.length - 1)}>Today</Button
				>{/if}
		</div>
		{#if !active}
			<div class="brQuiet row">
				{#if overview.runs_completed > 0 && overview.runs_completed === overview.targets_assessed && latest}
					First assessment complete. Changes appear after the next assessment.
				{:else if !day.runs}No scans finished {latest ? 'today' : 'on this day'}{:else}No new
					critical findings, coverage gaps or web assets in {plural(day.runs, 'scan')}{/if}
				{#if previous >= 0}<Button
						variant="link"
						size="sm"
						class="link"
						onclick={() => b.select(previous, previousTopic)}
						>{previousTopic
							? 'Review ' + label(previousTopic, b.days[previous][previousTopic].count) + ' · '
							: 'View '}{formatDay(b.days[previous].date)}<ArrowRight class="i sm" /></Button
					>{/if}
			</div>
		{/if}
		<div class="row brTools">
			{#if !big}<ChangeHistory briefing={b} {overview} {names} {maximize} />{/if}
			{#if active}
				<span class="row brProgress" aria-live="polite">
					<svg viewBox="0 0 20 20" aria-hidden="true"
						><circle cx="10" cy="10" r="8" stroke="var(--border)" /><circle
							cx="10"
							cy="10"
							r="8"
							stroke="var(--mint)"
							pathLength="100"
							stroke-dasharray="100"
							stroke-dashoffset={100 - (100 * read) / b.items.length}
						/></svg
					>
					{read} of {b.items.length} read<span class="sr-only"> in this browser</span>
				</span>
			{/if}
			{@render expand()}
			{#if !big && active}
				<Button
					variant="ghost"
					size="icon-sm"
					class="ico"
					aria-expanded={!collapsed}
					aria-label={collapsed ? 'Expand briefing' : 'Collapse briefing'}
					onclick={() => b.collapse(!collapsed)}
				>
					{#if collapsed}<ChevronDown class="i sm" />{:else}<ChevronUp class="i sm" />{/if}
				</Button>
			{/if}
		</div>
	</div>
	{#if active && !collapsed}
		{@const group = day[active]}
		{@const text = story(day, active, names)}
		<div class="brGrid">
			<div class="brItems">
				{#each b.items as topic (topic)}
					{@const item = meta[topic]}
					{@const Icon = item.icon}
					{@const name = label(topic, day[topic].count)}
					<button
						class="brItem"
						class:seen={b.seen(topic)}
						style:--tone={item.tone}
						aria-pressed={active === topic}
						aria-label={name + (b.seen(topic) ? ', read' : '')}
						onclick={() => b.choose(topic)}
					>
						<Icon class="i" /><span class="brLong">{name}</span><span class="brShort"
							>{day[topic].count} {item.short}</span
						>
						{#if b.seen(topic)}<Check class="i sm" />{:else}<ChevronRight class="i sm" />{/if}
					</button>
				{/each}
				{#if big}<p class="brMore">
						Days follow scan completion in UTC. New findings and assets require an earlier
						assessment of the same target. Read progress stays in this browser.
					</p>{/if}
			</div>
			<div class="brBody" style:--tone={meta[active].tone}>
				<div class="brStory">
					<div aria-live="polite">
						{#key day.date + active}
							<h3>
								{text.title}
								{#if group.examples.length}<time datetime={group.examples[0].at}
										>{time(group.examples[0].at)}</time
									>{/if}
							</h3>
							<p>{text.body}</p>
						{/key}
					</div>
					<div class="brActions">
						{#if big}
							<Button variant="link" size="sm" class="link" onclick={copy}
								><Copy class="i sm" />Copy briefing</Button
							>
						{:else}
							<Button variant="link" size="sm" class="link" onclick={maximize}
								>{active === 'critical'
									? 'Review critical findings'
									: active === 'coverage'
										? 'Review coverage gaps'
										: 'Review new assets'}
								<ArrowRight class="i sm" /></Button
							>
						{/if}
						<button
							class="brRead"
							aria-pressed={b.seen(active)}
							onclick={() => {
								if (b.toggleRead() && big) finish();
							}}><Check class="i sm" />{b.seen(active) ? 'Mark as unread' : 'Mark as read'}</button
						>
					</div>
				</div>
				<div class="brHistory">
					<div class="between">
						<b>{meta[active].short}</b><span class="brLegend"
							><i class="dot"></i>{group.count} on {formatDay(day.date)}</span
						>
					</div>
					<div class="brRibbon">
						{#each week as d, i (d.date)}
							{@const n = d[active].count}
							{@const hint = formatDay(d.date) + ', ' + label(active, n)}
							<Hint text={hint}
								>{#snippet child(props)}<button
										{...props}
										class="brBar"
										aria-pressed={d.date === day.date}
										aria-label={hint}
										onkeydown={move}
										onclick={() => b.select(start + i, active)}
									>
										{#if big}<span>{n}</span>{/if}
										<i style:height={n ? Math.max(8, (n / peak) * 100) + '%' : '1px'}></i>
									</button>{/snippet}</Hint
							>
						{/each}
					</div>
					{#if big}
						<div class="brScale">
							{#each week as d (d.date)}<span>{formatDay(d.date)}</span>{/each}
						</div>
					{:else}<div class="between">
							<span>{formatDay(week[0].date)}</span><span
								>{formatDay(week[week.length - 1].date)}</span
							>
						</div>{/if}
				</div>
				{#if big}
					<div class="brDetail">
						<h3>Assessment evidence</h3>
						{#key day.date + active + overview.generated_at}<Evidence
								{group}
								{names}
								topic={active}
								{...dayRange(day.date, overview.generated_at)}
							/>{/key}
						<p class="small mut">
							{#if active === 'critical'}Scan links show all critical findings, including those seen
								before {formatDay(day.date)}.{:else if active === 'web_assets'}Scan links show all
								web assets, including those seen before {formatDay(day.date)}.{:else}Each gap
								represents one failed or cancelled scan, or a completed scan that skipped
								vulnerability checks.{/if}
						</p>
					</div>
				{/if}
			</div>
		</div>
	{:else if big}
		<div class="brWeek">
			<h3>Activity by day</h3>
			<p class="sub">Scans are grouped by completion date in UTC.</p>
			<div class="brWeekRow">
				<span>Date</span><span>Scans</span><span>Critical</span><span>Gaps</span><span>Assets</span>
			</div>
			{#each week as d, i (d.date)}
				{@const available = topics.some((t) => d[t].count)}
				<button
					class="brWeekRow"
					aria-pressed={d.date === day.date}
					disabled={!available}
					onclick={() => b.select(start + i)}
				>
					<span>{formatDay(d.date)}</span><span>{d.runs}</span>
					{#each topics as t (t)}
						<span style:color={d[t].count ? meta[t].tone : undefined}>{d[t].count}</span>
					{/each}
				</button>
			{/each}
		</div>
	{/if}
{:else}
	<div class="brTop">
		<h2>Daily briefing</h2>
		<span class="sub">Daily history unavailable</span>
	</div>
{/if}
