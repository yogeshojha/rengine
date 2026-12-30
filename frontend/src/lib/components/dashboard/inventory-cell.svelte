<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import { Progress } from '$lib/components/ui/progress';
	import { SURFACE_ORDER, SurfaceDimension } from '$lib/config/surface';
	import {
		windowDays,
		type DashboardOverview,
		type DashboardWindowCounts
	} from '$lib/types/dashboard';
	import { formatCount } from '$lib/utilities/numbers';
	import { cappedCount, plural } from '$lib/utilities/strings';
	import type { WidgetHeading } from './overview/report';
	import { useScopedRoutes } from './scope-links';

	let {
		overview,
		totals,
		heading,
		big,
		maximize,
		onTargets
	}: {
		overview: DashboardOverview;
		totals: DashboardWindowCounts | null;
		heading: WidgetHeading;
		big: boolean;
		maximize: () => void;
		onTargets: () => void;
	} = $props();

	const routes = useScopedRoutes();
	const total = $derived(overview.targets_total);
	const rows = $derived(
		SURFACE_ORDER.map((spec) => ({
			...spec,
			label: spec.key === SurfaceDimension.VULNERABILITIES ? 'Open findings' : spec.label,
			metric: overview.surface.find((m) => m.key === spec.key),
			added: totals?.new.find((m) => m.key === spec.key),
			retired: overview.retired_in_window[spec.key]
		}))
	);
</script>

{@render heading(
	big
		? 'Current counts and changes in the last ' + windowDays(overview.window) + ' days'
		: 'Coverage across ' + plural(total, 'target')
)}

<div class="inventoryList" class:expanded={big}>
	{#if big}
		<div class="columns" aria-hidden="true">
			<span>Category</span><span>Targets with completed scans</span><span>New</span><span
				>Retired</span
			><span>Current</span>
		</div>
	{/if}
	{#each rows as row (row.key)}
		{@const covered = row.metric?.covered_targets ?? 0}
		{@const measured = !!covered || !!row.metric?.value}
		{@const coverage = formatCount(covered) + ' of ' + plural(total, 'target') + ' scanned'}
		<a href={routes.rows(row.key, '')} class="asset" title={row.label + ' · ' + coverage}>
			<span class="category"
				><row.icon class="size-4 shrink-0 text-muted-foreground" />{row.label}</span
			>
			<span class="coverage">
				<Progress
					value={covered}
					max={total}
					aria-label={row.label + ' coverage'}
					aria-valuetext={coverage}
					class="h-1.5 bg-muted"
				/>
				{#if big}<span>{formatCount(covered)} / {formatCount(total)}</span>{/if}
			</span>
			{#if big}
				<span class="change"
					><span>New </span>{measured && row.added
						? cappedCount(row.added.count, row.added.capped)
						: 'N/A'}</span
				>
				<span class="change"
					><span>Retired </span>{measured && row.retired != null
						? formatCount(row.retired)
						: 'N/A'}</span
				>
			{/if}
			<strong class:missing={!measured}
				>{measured && row.metric ? formatCount(row.metric.value) : 'Not scanned'}</strong
			>
			<ChevronRight class="size-3.5 shrink-0 text-muted-foreground" />
		</a>
	{/each}
</div>
<div class="foot between wrap">
	<span
		>{formatCount(overview.targets_assessed)} of {plural(total, 'target')} with completed scans</span
	>
	{#if big}
		<Button variant="link" size="sm" class="link" onclick={onTargets}
			>Review targets <ArrowRight /></Button
		>
	{:else}
		<Button variant="link" size="sm" class="link" onclick={maximize}
			>View inventory <ArrowRight /></Button
		>
	{/if}
</div>

<style>
	.inventoryList {
		container-type: inline-size;
		padding: 0 10px 8px;
	}
	.inventoryList .asset,
	.columns {
		display: grid;
		align-items: center;
		grid-template-columns: minmax(124px, 1.7fr) minmax(32px, 1fr) minmax(65px, auto) 14px;
		gap: 10px;
		padding: 10px;
		font-size: var(--text-sm);
		border-radius: 8px;
	}
	.asset:hover {
		background: var(--soft);
		color: var(--blue);
	}
	.category,
	.coverage {
		display: flex;
		align-items: center;
		gap: 9px;
	}
	strong {
		font-weight: 600;
		text-align: right;
	}
	.coverage,
	.missing,
	.change,
	.columns {
		font-size: var(--text-xs);
		color: var(--mut);
		font-weight: 400;
	}
	.coverage {
		white-space: nowrap;
	}
	.change,
	.columns span:nth-child(n + 3) {
		text-align: right;
	}
	.change span {
		position: absolute;
		clip-path: inset(50%);
	}
	.expanded .asset,
	.columns {
		grid-template-columns: minmax(134px, 1.5fr) minmax(145px, 2fr) repeat(3, minmax(68px, 1fr)) 14px;
		padding: 16px 12px;
	}
	@container (max-width:640px) {
		.columns {
			display: none;
		}
		.expanded .asset {
			grid-template-columns: 1fr 1fr auto 14px;
			gap: 6px;
			border-top: 1px solid var(--line);
		}
		.expanded .category {
			grid-column: span 2;
		}
		.expanded .coverage {
			grid-area: 2 / 1 / 3 / -1;
		}
		.expanded .change {
			grid-row: 3;
			text-align: left;
			white-space: nowrap;
		}
		.change span {
			position: static;
			clip-path: none;
		}
	}
	@container (max-width:295px) {
		.inventoryList:not(.expanded) .asset {
			grid-template-columns: 1fr auto 14px;
		}
		.inventoryList:not(.expanded) .coverage {
			grid-area: 2 / 1 / 3 / -1;
		}
	}
</style>
