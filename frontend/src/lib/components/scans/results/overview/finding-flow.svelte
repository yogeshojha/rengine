<script lang="ts">
	import type { TimelineScan, FindingLifespan } from '$lib/types/timeline';
	import type { Transitions } from './review';
	import { formatCount } from '$lib/utilities/numbers';
	import { formatDateTime } from '$lib/utilities/dates';

	let {
		flow,
		prior,
		onPick
	}: {
		flow: Transitions;
		prior: TimelineScan;
		onPick: (name: string, items: FindingLifespan[]) => void;
	} = $props();
	let added = $derived([...flow.first, ...flow.other]);
	let before = $derived(flow.again.length + flow.clean.length + flow.untested.length);
	let after = $derived(flow.again.length + added.length + flow.returned.length);
	let unit = $derived(84 / Math.max(1, before, after));
	let top = $derived((added.length + flow.returned.length) * unit);
	let middle = $derived(flow.again.length * unit);

	function band(x1: number, y1: number, x2: number, y2: number, n: number) {
		const cx = (x1 + x2) / 2,
			h = n * unit;
		return [
			'M',
			x1,
			y1,
			'C',
			cx,
			y1,
			cx,
			y2,
			x2,
			y2,
			'v',
			h,
			'C',
			cx,
			y2 + h,
			cx,
			y1 + h,
			x1,
			y1 + h,
			'Z'
		].join(' ');
	}
</script>

<div
	class="grid min-w-0 grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 border-t pt-3 lg:border-t-0 lg:border-l lg:pt-0 lg:pl-6"
>
	<div
		class="text-center"
		title={prior.started_at ? formatDateTime(prior.started_at) : 'Previous scan'}
	>
		<b class="text-xl font-semibold tracking-tight tabular-nums sm:text-2xl"
			>{formatCount(before)}</b
		>
		<p class="text-xs text-muted-foreground">Previous</p>
	</div>
	<div class="chart">
		<svg viewBox="0 0 380 120" preserveAspectRatio="none" aria-hidden="true">
			{#if added.length}<path d={band(190, 3, 378, 11, added.length)} fill="var(--info)" />{/if}
			{#if flow.returned.length}<path
					d={band(
						190,
						4 + unit * added.length,
						378,
						12 + unit * added.length,
						flow.returned.length
					)}
					fill="var(--sev-critical-ink)"
				/>{/if}
			{#if flow.again.length}<path
					d={band(2, 18, 378, 16 + top, flow.again.length)}
					fill="var(--series)"
				/>{/if}
			{#if flow.clean.length}<path
					d={band(
						2,
						22 + middle,
						190,
						117 - (flow.clean.length + flow.untested.length) * unit,
						flow.clean.length
					)}
					fill="var(--success)"
				/>{/if}
			{#if flow.untested.length}<path
					d={band(
						2,
						24 + middle + flow.clean.length * unit,
						190,
						119 - flow.untested.length * unit,
						flow.untested.length
					)}
					fill="var(--warning)"
				/>{/if}
			<rect y="18" width="5" height={unit * before} rx="2" fill="var(--muted-foreground)" />
			<rect x="375" y="11" width="5" height={unit * after} rx="2" fill="var(--muted-foreground)" />
		</svg>
		<div class="in">
			{#if added.length}<button class="text-info" onclick={() => onPick('Added findings', added)}
					>{added.length} {flow.other.length ? 'added' : 'new'}</button
				>{/if}
			{#if flow.returned.length}<button
					class="text-sev-critical-ink"
					onclick={() => onPick('Returned findings', flow.returned)}
					>{flow.returned.length} returned</button
				>{/if}
		</div>
		<button
			class="center"
			disabled={!flow.again.length}
			onclick={() => onPick('Seen again', flow.again)}
			>{formatCount(flow.again.length)} seen again</button
		>
		<div class="out">
			{#if flow.clean.length}<button
					class="text-success"
					onclick={() => onPick('Retested clean', flow.clean)}>{flow.clean.length} clean</button
				>{/if}
			{#if flow.untested.length}<button
					class="text-warning"
					onclick={() => onPick('Not retested', flow.untested)}
					>{flow.untested.length} untested</button
				>{/if}
		</div>
	</div>
	<div class="text-center">
		<b class="text-xl font-semibold tracking-tight tabular-nums sm:text-2xl">{formatCount(after)}</b
		>
		<p class="text-xs text-muted-foreground">This scan</p>
	</div>
</div>

<style>
	.chart {
		position: relative;
		height: 126px;
		container-type: inline-size;
		font-size: 0.8rem;
		font-weight: 600;
	}
	svg {
		width: 100%;
		height: 100%;
	}
	path {
		fill-opacity: 0.28;
	}
	button {
		white-space: nowrap;
		padding: 0.15rem 0.3rem;
		border-radius: 0.3rem;
	}
	button:enabled:hover {
		background: var(--accent);
		cursor: pointer;
	}
	.in,
	.out,
	.center {
		position: absolute;
		display: flex;
		align-items: center;
		flex-wrap: wrap;
	}
	.in {
		top: 0;
		right: 51%;
		justify-content: end;
	}
	.out {
		bottom: 0;
		left: 51%;
	}
	.center {
		left: 50%;
		top: 50%;
		transform: translate(-50%, -50%);
		background: color-mix(in srgb, var(--card) 74%, transparent);
	}
	@container (max-width:340px) {
		.in,
		.out {
			flex-direction: column;
			font-size: 0.7rem;
		}
		.in {
			align-items: end;
		}
		.out {
			align-items: start;
		}
	}
</style>
