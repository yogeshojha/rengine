<script lang="ts">
	import { tick, type Snippet } from 'svelte';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import Search from '@lucide/svelte/icons/search';
	import X from '@lucide/svelte/icons/x';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { SEVERITY_ORDER, severityLabel } from '$lib/config/vulnerabilities';
	import { plural } from '$lib/utilities/strings';
	import { formatCount } from '$lib/utilities/numbers';
	import { filterTargets, sortBy, type Column, type TargetView } from './target-view';
	import { tones, type targetRows } from './report';

	let {
		view = $bindable(),
		rows,
		expand,
		maximize,
		monitor,
		inspect,
		days,
		big = false,
		loading = false,
		failed = false
	}: {
		view: TargetView;
		rows: ReturnType<typeof targetRows>;
		expand: Snippet;
		maximize: () => void;
		monitor: () => void;
		inspect: (id: string) => void;
		days: number;
		big?: boolean;
		loading?: boolean;
		failed?: boolean;
	} = $props();

	let peak = $derived(rows[0]?.findings || 1);
	let levels = $derived(SEVERITY_ORDER.filter((k) => rows.some((t) => t.counts[k])));
	let matches = $derived(filterTargets(rows, view));
	let filtered = $derived(!!(view.query || view.severity));
	let input = $state<HTMLInputElement | null>(null);
	let trigger = $state<HTMLButtonElement | null>(null);
	async function search(open: boolean) {
		view = { ...view, searching: open, query: open ? view.query : '' };
		await tick();
		(open ? input : trigger)?.focus();
	}
</script>

{#snippet column(id: Column, label: string, cls = '')}
	{@const active = view.sort === id}
	<button
		class={cls}
		aria-label={'Sort by ' +
			label +
			(active ? (view.descending ? ', descending' : ', ascending') : '')}
		onclick={() => (view = sortBy(view, id))}
	>
		{label}
		{#if active && !view.descending}<ArrowUp class="i sm" />{:else}<ArrowDown
				class={active ? 'i sm' : 'i sm idleSort'}
			/>{/if}
	</button>
{/snippet}

<div class="cap between">
	<div>
		<h2><button onclick={maximize}>Targets by open findings</button></h2>
		<span class="sub" aria-live="polite">
			{#if filtered}{matches.length} of {plural(rows.length, 'target')}{view.severity
					? ' · ' + severityLabel(view.severity)
					: ''}
			{:else}{plural(rows.length, 'target')} in scope · Current snapshot{/if}
		</span>
	</div>
	<div class="row magtools">
		{#if !big && matches.length > 5}<Button variant="link" size="sm" class="link" onclick={maximize}
				>{'See all ' + matches.length}</Button
			>{/if}
		<Button
			variant="ghost"
			size="icon-sm"
			class="ico"
			aria-label="Search targets"
			aria-expanded={view.searching}
			bind:ref={trigger}
			onclick={() => search(!view.searching)}><Search class="i sm" /></Button
		>
		{@render expand()}
	</div>
</div>
{#if view.searching}
	<div class="row targetSearch">
		<Input
			bind:ref={input}
			type="search"
			aria-label="Filter targets by name"
			placeholder="Filter targets by name"
			value={view.query}
			oninput={(e) => (view = { ...view, query: e.currentTarget.value })}
			onkeydown={(e) => {
				if (e.key === 'Escape') {
					e.preventDefault();
					e.stopPropagation();
					search(false);
				}
			}}
		/>
		<Button
			variant="ghost"
			size="icon-sm"
			class="ico"
			aria-label="Close target search"
			onclick={() => search(false)}><X class="i sm" /></Button
		>
	</div>
{/if}
<div class="risklabels">
	{@render column('value', 'Target')}
	{@render column('findings', 'Findings')}
	{@render column('assets', 'Web assets', 'assetnum')}
	{@render column('fresh', 'New in ' + days + 'd', 'tchange')}
	{@render column('monitored', 'Monitoring', 'schedulecol')}
</div>
{#if loading || failed}<span class="empty"
		>{loading ? 'Loading targets…' : 'Target counts unavailable'}</span
	>
{:else if !matches.length}
	<div class="empty">
		No matching targets<Button
			variant="link"
			size="sm"
			class="link"
			onclick={() => (view = { ...view, query: '', severity: null })}>Reset filters</Button
		>
	</div>
{:else}
	{#each matches.slice(0, big ? matches.length : 5) as t (t.id)}
		<Hint
			text={levels
				.filter((k) => t.counts[k])
				.map((k) => severityLabel(k) + ' ' + t.counts[k])
				.join(' · ')}
			>{#snippet child(props)}<button
					{...props}
					class="riskrow"
					aria-haspopup="dialog"
					onclick={() => inspect(t.id)}
				>
					<span class="mono">{t.value}</span>
					<span class="meter"
						><b>{t.findings === null ? 'N/A' : formatCount(t.findings)}</b>
						<span class="stack"
							>{#each levels as k (k)}<i
									style:width={(100 * (t.counts[k] ?? 0)) / peak + '%'}
									style:color={tones[k]}
									style:opacity={view.severity && k !== view.severity ? 0.28 : 1}
								></i>{/each}</span
						>
					</span>
					<span class="assetnum mid">{t.assets === null ? 'N/A' : formatCount(t.assets)}</span><span
						class="tchange mid">{t.fresh === null ? 'N/A' : formatCount(t.fresh) + ' new'}</span
					>
					<span class="schedulecol" class:mint={t.monitored} class:mut={!t.monitored}
						>{t.monitored ? 'Scheduled' : 'Unscheduled'}</span
					><ChevronRight class="i sm" />
				</button>{/snippet}</Hint
		>
	{/each}
{/if}
<div class="foot between">
	<div class="row wrap">
		{#each levels as k (k)}<Hint
				text={view.severity === k
					? 'Show all severities'
					: 'Only targets with ' + severityLabel(k).toLowerCase() + ' findings'}
				>{#snippet child(props)}<button
						{...props}
						class="row legendKey"
						aria-pressed={view.severity === k}
						onclick={() => (view = { ...view, severity: view.severity === k ? null : k })}
						><i class="dot" style:color={tones[k]}></i>{severityLabel(k)}</button
					>{/snippet}</Hint
			>{/each}
	</div>
	<Button variant="link" size="sm" class="link" onclick={monitor}>Monitoring <ArrowRight /></Button>
</div>
