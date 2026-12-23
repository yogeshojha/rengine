<script lang="ts">
	import type { Snippet } from 'svelte';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { plural, percentLabel } from '$lib/utilities/strings';
	import type { DashboardRisk, DashboardWindowCount } from '$lib/types/dashboard';
	import { useScopedRoutes } from '../scope-links';
	import { tones } from './report';

	let {
		risk,
		days,
		fresh,
		maximize,
		expand
	}: {
		risk: DashboardRisk;
		days: number;
		fresh?: DashboardWindowCount;
		maximize: () => void;
		expand: Snippet;
	} = $props();
	const routes = useScopedRoutes();
	let active = $state<string | null>(null);
	let rows = $derived.by(() => {
		let offset = 0;
		return risk.by_severity
			.filter((d) => d.count)
			.map((d) => {
				const share = (100 * d.count) / Math.max(1, risk.total);
				const gap = share === 100 ? 0 : Math.min(1.15, share * 0.36);
				const row = { ...d, share, offset, gap };
				offset += share;
				return row;
			});
	});
	let current = $derived(rows.find((d) => d.severity === active));
	const link = (severity: string) => routes.rows(Dim.VULNERABILITIES, 'severity:' + severity);
</script>

<div class="cap between">
	<h2><button onclick={maximize}>Open findings</button></h2>
	<div class="row magtools">
		<Button variant="link" size="sm" class="link" href={routes.rows(Dim.VULNERABILITIES, '')}
			>View all <ArrowRight /></Button
		>{@render expand()}
	</div>
</div>
<div class="distBody">
	<div class="donut">
		<svg viewBox="0 0 200 200" aria-hidden="true">
			{#if !rows.length}<circle
					cx="100"
					cy="100"
					r="83"
					fill="none"
					stroke="var(--line)"
					stroke-width="12"
				/>{/if}
			{#each rows as d (d.severity)}
				<a
					href={link(d.severity)}
					tabindex="-1"
					aria-label={d.label}
					onmouseenter={() => (active = d.severity)}
					onmouseleave={() => (active = null)}
				>
					<circle
						cx="100"
						cy="100"
						r="83"
						fill="none"
						pathLength="100"
						stroke={tones[d.severity]}
						stroke-width={active === d.severity ? 17 : 13}
						stroke-dasharray={d.share - d.gap + ' 100'}
						stroke-dashoffset={-d.offset - d.gap / 2}
						opacity={active && d.severity !== active ? 0.3 : 1}
						transform="rotate(-90 100 100)"
					/>
				</a>
			{/each}
		</svg>
		<div class="center">
			<b>{current?.count ?? risk.total}</b><span class="sub">{current?.label ?? 'Total open'}</span>
		</div>
	</div>
	<div class="legends">
		{#each rows as d (d.severity)}
			<a
				class="legend"
				class:lit={active === d.severity}
				href={link(d.severity)}
				onfocus={() => (active = d.severity)}
				onblur={() => (active = null)}
				onmouseenter={() => (active = d.severity)}
				onmouseleave={() => (active = null)}
			>
				<span class="row"><i class="dot" style:color={tones[d.severity]}></i>{d.label}</span><b
					>{d.count}</b
				><span class="mut">{percentLabel(d.share)}</span><ChevronRight class="i sm" />
			</a>
		{/each}
	</div>
</div>
<div class="foot between">
	{#if fresh}<span>{plural(fresh.count, 'new finding')} in {days} days</span><Button
			variant="link"
			size="sm"
			class="link"
			href={routes.rows(Dim.VULNERABILITIES, fresh.query)}>See new <ArrowRight /></Button
		>{:else}<span>Current snapshot</span>{/if}
</div>
