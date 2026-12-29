<script lang="ts">
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
	import type { DashboardOverview } from '$lib/types/dashboard';
	import { usePrograms } from '../overview/feeds.svelte';
	import Programs from '../programs-cell.svelte';

	let { projectId, overview }: { projectId: string; overview: DashboardOverview } = $props();
	const feed = usePrograms(() => ({ projectId, overview }));
	let expanded = $state(false);
	let filter = $state('all');
</script>

{#snippet heading(description: string)}
	<div class="cap between">
		<div>
			<h2>Bug bounty updates</h2>
			<span class="sub">{description}</span>
		</div>
		{#if expanded}
			<Button variant="link" size="sm" class="link" onclick={() => (expanded = false)}
				>Show less</Button
			>
		{/if}
	</div>
{/snippet}

{#if dashboardLayout.visible('programs')}
	<div class="asm">
		<Card.Root class="card programs gap-0 py-0 shadow-none" data-widget="programs">
			<Programs
				{feed}
				period={overview.window}
				big={expanded}
				{heading}
				bind:filter
				maximize={() => (expanded = true)}
			/>
		</Card.Root>
	</div>
{/if}
