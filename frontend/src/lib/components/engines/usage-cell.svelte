<script lang="ts">
	import Hint from '$lib/components/hint.svelte';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';

	interface Props {
		scans: number;
		schedules: number;
		lastUsedAt: string | null;
	}

	let { scans, schedules, lastUsedAt }: Props = $props();

	const counts = $derived(
		[scans ? plural(scans, 'scan') : '', schedules ? plural(schedules, 'schedule') : '']
			.filter(Boolean)
			.join(' · ')
	);
</script>

<div class="min-w-0 text-xs leading-5">
	{#if counts}
		<div class="tabular-nums">{counts}</div>
	{:else if !lastUsedAt}
		<span class="text-muted-foreground">Not used</span>
	{/if}
	{#if lastUsedAt}
		<Hint text={formatDateTime(lastUsedAt)}>
			{#snippet child(props)}
				<span {...props} class="text-2xs whitespace-nowrap text-muted-foreground">
					{relativeTime(lastUsedAt)}
				</span>
			{/snippet}
		</Hint>
	{/if}
</div>
