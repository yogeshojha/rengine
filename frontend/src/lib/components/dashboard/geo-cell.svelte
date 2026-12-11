<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { useScopedRoutes } from './scope-links';
	import { goto } from '$app/navigation';
	import Cell from './cell.svelte';
	import Globe from '$lib/components/scans/results/overview/globe.svelte';
	import CountryFlag from '$lib/components/scans/results/country-flag.svelte';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { countryName } from '$lib/config/country-geo';
	import type { Facet } from '$lib/utilities/scan-insights';
	import { percentLabel, pluralWord } from '$lib/utilities/strings';

	const routes = useScopedRoutes();

	interface Props {
		countries: Facet[] | null;
		scanId?: string | null;
		loading?: boolean;
		class?: string;
	}

	let { countries, scanId = null, loading = false, class: className = '' }: Props = $props();

	const TOP = 5;
	const SPEC = SURFACE[SurfaceDimension.IPS];
	const link = (code: string) =>
		routes.results(SPEC.tab, scanId, { [SPEC.queryParam]: `country:${code.toUpperCase()}` });

	let entries = $derived((countries ?? []).map((f) => ({ code: f.value, count: f.count })));
	let total = $derived(entries.reduce((n, e) => n + e.count, 0));
	let top = $derived(entries.slice(0, TOP));
	let rest = $derived(entries.length - top.length);
	let restCount = $derived(entries.slice(TOP).reduce((n, e) => n + e.count, 0));
	let max = $derived(Math.max(1, ...top.map((e) => e.count)));
	let active = $state<string | null>(null);
</script>

<Cell
	id="geo"
	description="IP addresses by country"
	href={routes.results(SPEC.tab, scanId)}
	hrefLabel={SPEC.label}
	loading={loading && !countries}
	class={className}
>
	<div class="flex flex-col items-center gap-3">
		<Globe
			{entries}
			size={160}
			class="w-40"
			activeCode={active}
			onPick={(code) => goto(link(code))}
			onHover={(code) => (active = code)}
		/>
		<ul class="flex w-full flex-col gap-1.5">
			{#each top as e (e.code)}
				<li>
					<a
						href={link(e.code)}
						class="group flex flex-col gap-1 rounded-sm"
						onmouseenter={() => (active = e.code)}
						onmouseleave={() => (active = null)}
					>
						<span class="flex items-center gap-2 text-sm">
							<CountryFlag code={e.code} showCode={false} class="shrink-0" />
							<span class="min-w-0 flex-1 truncate group-hover:text-foreground">
								{countryName(e.code)}
							</span>
							<span class="font-medium tabular-nums">{formatCount(e.count)}</span>
							<span class="w-9 text-right text-2xs text-muted-foreground tabular-nums">
								{percentLabel(total ? (e.count / total) * 100 : 0)}
							</span>
						</span>
						<span class="h-0.5 w-full overflow-hidden rounded-full bg-muted">
							<span
								class="block h-full rounded-full bg-series transition-opacity {active &&
								active !== e.code
									? 'opacity-40'
									: ''}"
								style="width:{Math.max(1.5, (e.count / max) * 100)}%"
							></span>
						</span>
					</a>
				</li>
			{/each}
		</ul>
	</div>
	{#snippet footer()}
		{#if rest > 0}
			<span>
				{formatCount(restCount)} more in {rest} other {pluralWord(rest, 'country', 'countries')}
			</span>
		{:else}
			<span>{formatCount(total)} addresses with a country</span>
		{/if}
	{/snippet}
</Cell>
