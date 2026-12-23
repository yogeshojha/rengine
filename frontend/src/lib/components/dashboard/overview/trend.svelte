<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';
	import { formatDay } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';
	import type { ChartView } from './report';

	let {
		view = $bindable(),
		days,
		series,
		expanded = false,
		onDay
	}: {
		view: ChartView;
		days: { date: string }[];
		series: { name: string; color: string; values: number[] }[];
		expanded?: boolean;
		onDay?: (index: number) => void;
	} = $props();
	const uid = $props.id();
	let width = $state(360),
		height = $state(175);
	let inspecting = $state(false);
	let selected = $derived(days.findIndex((day) => day.date === view.date));
	let index = $derived(selected < 0 ? days.length - 1 : selected);
	let visible = $derived(series.filter((s) => !view.hidden.includes(s.name)));
	let peak = $derived(Math.max(1, ...visible.flatMap((s) => s.values)));
	let step = $derived(Math.ceil(peak / 4));
	let left = $derived(24 + String(4 * step).length * 6);
	let right = $derived(width - 26);
	let bottom = $derived(height - 30);
	let ticks = $derived(Math.min(days.length, Math.max(2, Math.floor(width / 72))));
	const x = (i: number) => left + ((right - left) * i) / Math.max(1, days.length - 1);
	const y = (n: number) => bottom - ((bottom - 16) * n) / (4 * step);
	const line = (values: number[]) =>
		values.map((n, i) => (i ? 'L' : 'M') + x(i) + ',' + y(n)).join(' ');
	const desc = (i: number) =>
		visible.map((s) => s.name + ' ' + formatCount(s.values[i])).join(' · ');
	function toggle(name: string) {
		const hidden = view.hidden.includes(name)
			? view.hidden.filter((s) => s !== name)
			: [...view.hidden, name];
		view = { ...view, hidden: hidden.length === series.length ? [] : hidden };
	}
	function inspect(i: number) {
		inspecting = true;
		if (i !== selected) view = { ...view, date: days[i].date };
	}
	function point(event: MouseEvent) {
		const el = event.currentTarget as HTMLElement;
		const px = event.clientX - el.getBoundingClientRect().left;
		return Math.max(
			0,
			Math.min(days.length - 1, Math.round(((px - left) / (right - left)) * (days.length - 1)))
		);
	}
	function keys(event: KeyboardEvent) {
		switch (event.key) {
			case 'ArrowDown':
			case 'ArrowLeft':
				inspect(Math.max(0, index - 1));
				break;
			case 'ArrowUp':
			case 'ArrowRight':
				inspect(Math.min(days.length - 1, index + 1));
				break;
			case 'Home':
				inspect(0);
				break;
			case 'End':
				inspect(days.length - 1);
				break;
			case 'Enter':
				onDay?.(index);
				break;
			default:
				return;
		}
		event.preventDefault();
		event.stopPropagation();
	}
</script>

{#if days.length}
	<div class="key row">
		{#each series as s (s.name)}
			{@const shown = !view.hidden.includes(s.name)}
			<Hint
				text={!shown
					? 'Show ' + s.name
					: visible.length === 1
						? 'Show all series'
						: 'Hide ' + s.name}
				>{#snippet child(props)}<button
						{...props}
						class="row legendKey"
						aria-pressed={shown}
						onclick={() => toggle(s.name)}
						><i class="dot" style:color={s.color}></i>{s.name}<b
							>{formatCount(s.values.reduce((a, b) => a + b, 0))}</b
						></button
					>{/snippet}</Hint
			>
		{/each}
	</div>
	<div class="chart" class:expanded>
		<div
			class="plot"
			bind:clientWidth={width}
			bind:clientHeight={height}
			tabindex="0"
			role="slider"
			aria-label="Inspect day"
			aria-valuemin={1}
			aria-valuemax={days.length}
			aria-valuenow={index + 1}
			aria-valuetext={formatDay(days[index].date) + ' ' + desc(index)}
			onkeydown={keys}
			onpointermove={(e) => {
				if (e.isPrimary) inspect(point(e));
			}}
			onpointerleave={() => (inspecting = false)}
			onpointercancel={() => (inspecting = false)}
			onfocus={() => (inspecting = true)}
			onblur={() => (inspecting = false)}
			onclick={(e) => {
				const i = point(e);
				inspect(i);
				onDay?.(i);
			}}
		>
			<svg {width} {height} aria-hidden="true">
				{#each [0, 1, 2, 3, 4] as k (k)}
					<path
						d={'M' + left + ' ' + y(k * step) + 'H' + right}
						stroke="var(--border)"
						stroke-dasharray="3 4"
					/>
					<text x={left - 12} y={y(k * step) + 4} text-anchor="end">{k * step}</text>
				{/each}
				{#each Array(ticks) as _, k (k)}
					{@const i = Math.round((k * (days.length - 1)) / Math.max(1, ticks - 1))}
					<text x={x(i)} y={bottom + 23} text-anchor="middle">{formatDay(days[i].date)}</text>
				{/each}
				{#each visible as s, j (s.name)}
					{#if j === 0 || s.values.some(Boolean)}
						<g style:color={s.color}>
							{#if !j}
								<defs
									><linearGradient id={uid} x1="0" x2="0" y1="0" y2="1"
										><stop stop-color="currentColor" stop-opacity=".23" /><stop
											offset="1"
											stop-color="currentColor"
											stop-opacity=".01"
										/></linearGradient
									></defs
								>
								<path
									d={line(s.values) + ' L' + right + ',' + bottom + ' H' + left + ' Z'}
									fill={'url(#' + uid + ')'}
								/>
							{/if}
							<path
								d={line(s.values)}
								fill="none"
								stroke="currentColor"
								stroke-width={expanded ? 2.6 : 2}
								stroke-linejoin="round"
								stroke-dasharray={j === 2 ? '2 4' : j ? '5 4' : undefined}
							/>
							{#each s.values as n, i (i)}
								<circle
									cx={x(i)}
									cy={y(n)}
									r={(inspecting || expanded) && index === i ? 6 : j ? 2.5 : 3.6}
									stroke="var(--card)"
									fill="currentColor"
									stroke-width="1.4"
								/>
								{#if expanded && !j && days.length <= 8}<text
										x={x(i)}
										y={y(n) - 11}
										text-anchor="middle">{n}</text
									>{/if}
							{/each}
						</g>
					{/if}
				{/each}
				{#if inspecting || expanded}<path
						d={'M' + x(index) + ' 10V' + bottom}
						stroke="var(--mut)"
						stroke-dasharray="3 4"
					/>{/if}
			</svg>
			{#if inspecting && !expanded}<div
					class="tip"
					style:left={Math.max(0, Math.min(width - 175, x(index) - 78)) + 'px'}
				>
					<b>{formatDay(days[index].date, true)}</b><br />{desc(index)}
				</div>{/if}
		</div>
	</div>
	{#if expanded}<div class="readout between">
			<span>{formatDay(days[index].date, true)} · {desc(index)}</span>{#if onDay}<Button
					variant="link"
					size="sm"
					class="link"
					onclick={() => onDay?.(index)}>Day details <ArrowRight /></Button
				>{/if}
		</div>{/if}
{:else}<div class="empty">No daily history</div>{/if}
