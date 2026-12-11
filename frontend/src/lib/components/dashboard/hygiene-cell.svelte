<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { useScopedRoutes } from './scope-links';
	import Cell from './cell.svelte';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { CHECK_BY_KEY, HYGIENE_ANY, hygieneQuery } from '$lib/config/hygiene';
	import type { HygieneSummary } from '$lib/utilities/scan-insights';
	import { percentLabel } from '$lib/utilities/strings';

	const routes = useScopedRoutes();

	interface Props {
		hygiene: HygieneSummary | null;
		scanId?: string | null;
		loading?: boolean;
		class?: string;
	}

	let { hygiene, scanId = null, loading = false, class: className = '' }: Props = $props();

	const TOP = 7;
	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const ANY_QUERY = hygieneQuery(HYGIENE_ANY);
	let rows = $derived(
		(hygiene?.checks ?? [])
			.filter((c) => c.applicable > 0 && c.failing > 0)
			.map((c) => ({
				key: c.key,
				label: CHECK_BY_KEY[c.key]?.label ?? c.key.replace(/_/g, ' '),
				share: (c.failing / c.applicable) * 100,
				failing: c.failing,
				href: routes.results(WEB.tab, scanId, { [WEB.queryParam]: c.query })
			}))
			.sort((a, b) => b.share - a.share)
			.slice(0, TOP)
	);
</script>

<Cell
	id="hygiene"
	description="Failing share per check"
	href={routes.results(WEB.tab, scanId, { [WEB.queryParam]: ANY_QUERY })}
	hrefLabel="All failing"
	hrefHint={ANY_QUERY}
	loading={loading && !hygiene}
	class={className}
>
	{#if rows.length}
		<ul class="flex flex-col gap-0.5">
			{#each rows as r (r.key)}
				<li>
					<a
						href={r.href}
						class="grid min-h-6 grid-cols-[minmax(0,10rem)_minmax(2rem,1fr)_2.75rem] items-center gap-2.5 py-0.5 text-xs hover:text-foreground"
					>
						<span class="wrap-anywhere text-muted-foreground">{r.label}</span>
						<span class="h-1.5 overflow-hidden rounded-full bg-muted">
							<span class="block h-full rounded-full bg-series" style="width:{r.share}%"></span>
						</span>
						<span class="text-right font-medium tabular-nums">{percentLabel(r.share)}</span>
					</a>
				</li>
			{/each}
		</ul>
	{:else}
		<span class="text-sm text-muted-foreground">No failing checks</span>
	{/if}
	{#snippet footer()}
		{#if hygiene}
			<span>
				{formatCount(hygiene.evaluated)} checked{#if hygiene.pending}{` · ${formatCount(hygiene.pending)} pending`}{/if}
			</span>
		{/if}
	{/snippet}
</Cell>
