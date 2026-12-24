<script lang="ts">
	import { onMount } from 'svelte';
	import { relativeTime, formatDateTime } from '$lib/utilities/dates';
	import { dashboardStore as store } from '$lib/stores/dashboard.svelte';
	import Hint from '$lib/components/hint.svelte';
	let { at }: { at: string } = $props();
	let tick = $state(0);
	onMount(() => {
		const timer = setInterval(() => tick++, 30000);
		return () => clearInterval(timer);
	});
	const age = $derived.by(() => {
		void tick;
		return relativeTime(at);
	});
</script>

<Hint text={'Data as of ' + formatDateTime(at)}>
	{#snippet child(props)}
		<span {...props} class:hi={!!store.error} role="status"
			>{store.error
				? 'Refresh failed · Saved snapshot ' + age
				: store.loading
					? 'Refreshing…'
					: 'Updated ' + age}</span
		>
	{/snippet}
</Hint>
