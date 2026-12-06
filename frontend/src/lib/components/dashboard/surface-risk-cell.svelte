<script lang="ts">
	import { useScopedRoutes } from './scope-links';
	import Cell from './cell.svelte';
	import SurfaceRiskRows from './surface-risk-rows.svelte';
	import SurfaceRiskDialog from './surface-risk-dialog.svelte';
	import { Button } from '$lib/components/ui/button';
	import Stat from '$lib/components/stat.svelte';
	import {
		ACTIONABLE_SEVERITIES,
		SEVERITY_FILL,
		SEVERITY_ORDER,
		severityLabel
	} from '$lib/config/vulnerabilities';
	import { ACT_QUERY, SURFACE_RISK_ROWS } from '$lib/config/dashboard';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import type { DashboardSurfaceRisk } from '$lib/types/dashboard';
	import type { TargetScope } from '$lib/utilities/surface-scope';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';

	const routes = useScopedRoutes();

	interface Props {
		data: DashboardSurfaceRisk | null;
		loading?: boolean;
		class?: string;
		onScope?: (scope: TargetScope) => void;
	}

	let { data, loading = false, class: className = '', onScope }: Props = $props();

	let open = $state(false);
	let rows = $derived((data?.rows ?? []).slice(0, SURFACE_RISK_ROWS));
	let present = $derived(
		SEVERITY_ORDER.filter((s) => (data?.rows ?? []).some((r) => r.by_severity[s]))
	);
	let more = $derived(Math.max(0, (data?.scanned ?? 0) - rows.length));

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const VULNS = SURFACE[SurfaceDimension.VULNERABILITIES];
	let liveHref = $derived(routes.results(WEB.tab, undefined, { [WEB.queryParam]: 'is:live' }));
	let findingsHref = $derived(routes.results(VULNS.tab));
	let actionableHref = $derived(
		routes.results(VULNS.tab, undefined, {
			[VULNS.queryParam]: `severity:[${ACTIONABLE_SEVERITIES.join(',')}]`
		})
	);
	let actHref = $derived(routes.results(VULNS.tab, undefined, { [VULNS.queryParam]: ACT_QUERY }));
</script>

<Cell
	id="surface-risk"
	description="Live web assets against open findings, per target"
	loading={loading && !data}
	class={className}
>
	{#snippet tools()}
		{#if data}
			<Button variant="outline" size="sm" class="h-7 text-xs" onclick={() => (open = true)}>
				All targets
				<span class="text-muted-foreground tabular-nums">{formatCount(data.scanned)}</span>
			</Button>
		{/if}
	{/snippet}
	{#if data}
		<div class="grid grid-cols-3 gap-2">
			<Stat boxed size="sm" label="Live web assets" value={data.live} href={liveHref} />
			<Stat boxed size="sm" label="Open findings" value={data.findings} href={findingsHref} />
			<Stat boxed size="sm" label="Actionable">
				{#snippet number()}
					<a
						href={actionableHref}
						class="hit-24 hover:text-primary {data.actionable
							? 'text-sev-critical-ink'
							: 'text-muted-foreground'}"
					>
						{formatCount(data.actionable)}
					</a>
				{/snippet}
				{#snippet sub()}
					<a href={actHref} class="hit-24 wrap-anywhere hover:text-primary"
						>{formatCount(data.act)} act now</a
					>
				{/snippet}
			</Stat>
		</div>
		{#if rows.length}
			<SurfaceRiskRows {rows} onScope={onScope && ((id) => onScope({ targetIds: [id] }))} />
		{:else}
			<span class="text-sm text-muted-foreground">Not scanned</span>
		{/if}
	{:else}
		<span class="text-sm text-muted-foreground">Surface against risk not loaded</span>
	{/if}
	{#snippet footer()}
		<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
			<span class="flex items-center gap-1.5">
				<span class="size-2.5 rounded-[2px]" style="background:var(--series)"></span>
				Live web assets
			</span>
			{#each present as s (s)}
				<span class="flex items-center gap-1.5">
					<span class="size-2.5 rounded-[2px]" style="background:{SEVERITY_FILL[s]}"></span>
					{severityLabel(s)}
				</span>
			{/each}
		</div>
		{#if more}
			<span>{plural(more, 'more scanned target', 'more scanned targets')}</span>
		{/if}
	{/snippet}
</Cell>

<SurfaceRiskDialog bind:open {onScope} />
