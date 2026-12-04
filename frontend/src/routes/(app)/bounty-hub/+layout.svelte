<script lang="ts">
	import FeaturePage from '$lib/components/feature-page.svelte';
	import { Capability } from '$lib/config/capabilities';
	import { Feature } from '$lib/config/features';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';

	let { children } = $props();
</script>

{#if capabilitiesStore.has(Capability.BOUNTY_PROGRAMS)}
	<FeaturePage feature={Feature.BOUNTY_HUB}>
		{@render children()}
	</FeaturePage>
{:else if capabilitiesStore.hasFetched}
	{@render children()}
{/if}
