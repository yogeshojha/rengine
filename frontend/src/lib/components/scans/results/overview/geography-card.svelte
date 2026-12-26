<script lang="ts">
	import * as Card from '$lib/components/ui/card';
	import type { InsightTally } from '$lib/utilities/scan-insights';
	import { plural } from '$lib/utilities/strings';
	import { formatDayOrDate } from '$lib/utilities/dates';
	import GeoPanel from './geo-panel.svelte';
	let {
		geography,
		total,
		ready,
		observed,
		wide = false,
		onPick
	}: {
		geography: InsightTally[];
		total: number;
		ready: boolean;
		wide?: boolean;
		observed?: string | null;
		onPick: (code: string) => void;
	} = $props();
</script>

<Card.Root class="gap-1 py-0">
	<div class="px-5 pt-4">
		<h3 class="font-semibold">IP geography</h3>
		<p class="text-xs text-muted-foreground">
			{plural(total, 'IP address', 'IP addresses')} · {plural(
				geography.length,
				'country',
				'countries'
			)}
			{#if observed}
				· {formatDayOrDate(observed)}{/if}
		</p>
	</div>
	<GeoPanel
		{geography}
		{total}
		unfinished={false}
		{ready}
		class="grow gap-2 pt-0 {wide ? 'mx-auto max-w-3xl sm:flex-row sm:gap-8' : ''}"
		{onPick}
	/>
</Card.Root>
