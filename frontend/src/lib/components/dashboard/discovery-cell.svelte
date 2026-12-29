<script lang="ts">
	import { SvelteSet } from 'svelte/reactivity';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Inbox from '@lucide/svelte/icons/inbox';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import EstateSheet from '$lib/components/targets/estate-sheet.svelte';
	import { EstateTriageState } from '$lib/config/estate';
	import { ROUTES } from '$lib/config/routes';
	import { dashboardStore } from '$lib/stores/dashboard.svelte';
	import type { DashboardDiscovery, DashboardOverview } from '$lib/types/dashboard';
	import { relativeTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { isScoped } from '$lib/utilities/surface-scope';
	import type { WidgetHeading } from './overview/report';
	import { useScopedRoutes } from './scope-links';

	let {
		overview,
		discovery,
		big,
		heading
	}: {
		overview: DashboardOverview;
		discovery: DashboardDiscovery | null;
		big: boolean;
		heading: WidgetHeading;
	} = $props();
	const routes = useScopedRoutes();
	let open = $state(false);
	let removed = new SvelteSet<string>();
	let selected = $state<string | null>(null);
	let ids = $derived(new Set(overview.targets.map((t) => t.id)));
	let records = $derived(
		(discovery?.domains ?? []).flatMap((d) => {
			const sources = d.sources.filter((s) => ids.has(s.target_id));
			if (!sources.length) return [];
			// Project evidence can combine several sources. Keep only the in-scope attribution.
			const complete = sources.length === d.sources.length;
			const observed = sources
				.map((s) => s.observed_at)
				.filter((at): at is string => !!at)
				.sort()
				.at(-1);
			return [
				{
					...d,
					observed,
					signals: complete ? d.signals : [],
					state: EstateTriageState.OPEN,
					target_id: null,
					program: null,
					dossier: null,
					sources: sources.map((s) => ({ ...s, scan_id: null }))
				}
			];
		})
	);
	let pending = $derived(records.filter((d) => !removed.has(d.domain)));
	let capped = $derived(!!discovery && discovery.untracked > discovery.domains.length);
	let count = $derived(
		isScoped(routes.scope)
			? pending.length
			: Math.max(
					0,
					(discovery?.untracked ?? 0) - records.filter((d) => removed.has(d.domain)).length
				)
	);
	let description = $derived(
		!discovery
			? undefined
			: isScoped(routes.scope) && capped
				? plural(pending.length, 'domain') + ' in project preview'
				: plural(count, 'domain') + ' awaiting review'
	);
	function review(domain: string | null) {
		selected = domain;
		open = true;
	}
	function close(next: boolean) {
		open = next;
		if (!open && removed.size) dashboardStore.refresh();
	}
</script>

{#snippet tools()}
	{#if pending.length}<Button variant="link" size="sm" class="link" onclick={() => review(null)}
			>Review <ArrowRight /></Button
		>{/if}
{/snippet}
{@render heading(
	description ??
		(dashboardStore.failedSlices.includes('discovery') ? 'Inbox unavailable' : 'Loading domains…'),
	tools
)}
{#each pending.slice(0, big ? pending.length : 4) as d (d.domain)}
	<button class="detailRow" onclick={() => review(d.domain)}>
		<span
			><strong class="mono">{d.domain}</strong><span class="sub"
				>{d.signals[0]?.label ? d.signals[0].label + ' · ' : ''}{d.sources[0].target_value}</span
			></span
		>
		<time class="mut">{d.observed ? relativeTime(d.observed) : ''}</time>
		<ChevronRight class="i sm" />
	</button>
{:else}
	<div class="empty">
		<Inbox class="mx-auto size-6 stroke-[1.5] mut" />
		<span
			>{!discovery
				? dashboardStore.failedSlices.includes('discovery')
					? 'Inbox unavailable'
					: 'Loading…'
				: capped
					? 'No matching preview rows'
					: 'No pending domains'}</span
		>
	</div>
{/each}
<div class="foot between">
	<span
		>{capped || (!big && pending.length > 4)
			? Math.min(big ? pending.length : 4, pending.length) + ' shown'
			: 'Untracked domains'}</span
	>
	<Button variant="link" size="sm" class="link" href={ROUTES.targets}
		>Project inventory <ArrowRight /></Button
	>
</div>
<EstateSheet
	{open}
	onOpenChange={close}
	title="Asset discovery inbox"
	description={selected ?? description}
	domains={selected ? records.filter((d) => d.domain === selected) : pending}
	onAdded={(domain) => removed.add(domain)}
	onTriaged={(domain, state) => {
		if (state === EstateTriageState.DISMISSED) removed.add(domain);
		else removed.delete(domain);
	}}
/>
