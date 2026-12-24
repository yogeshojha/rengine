<script lang="ts">
	import { dashboardApi } from '$lib/api/dashboard';
	import { Button } from '$lib/components/ui/button';
	import type { ReviewEvent } from '$lib/types/dashboard';
	import { formatDateTime } from '$lib/utilities/dates';
	let { projectId, event }: { projectId: string; event: ReviewEvent } = $props();
	const labels = {
		claim: 'claimed the group',
		release: 'released the group',
		review: 'marked reviewed',
		reopen: 'returned it to pending'
	};
	let earlier = $state.raw<ReviewEvent[]>([]);
	let error = $state(false);
	let busy = $state(false);
	const oldest = $derived(earlier.at(-1) ?? event);
	async function load() {
		busy = true;
		try {
			const next = await dashboardApi.reviewHistory(projectId, event.finding_id, oldest.revision);
			earlier = [...earlier, ...next];
		} catch {
			error = true;
		} finally {
			busy = false;
		}
	}
</script>

<div class="space-y-2 px-5 py-4 text-xs">
	<h4 class="font-semibold">Team activity</h4>
	{#each [event, ...earlier] as entry (entry.id)}
		<p class="wrap-anywhere">
			{entry.actor ?? 'Former member'}
			{labels[entry.action]}
			<time class="text-muted-foreground" datetime={entry.created_at}
				>{formatDateTime(entry.created_at)}</time
			>
		</p>
	{/each}
	{#if oldest.revision > 1}<Button
			variant="link"
			size="sm"
			disabled={busy}
			onclick={() => {
				error = false;
				void load();
			}}>{error ? 'Retry' : busy ? 'Loading…' : 'Earlier activity'}</Button
		>
	{:else}<p class="text-muted-foreground">Start of review history</p>{/if}
</div>
