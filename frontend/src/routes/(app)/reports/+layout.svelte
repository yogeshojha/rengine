<script lang="ts">
	import FeaturePage from '$lib/components/feature-page.svelte';
	import { Feature } from '$lib/config/features';

	let { children } = $props();
</script>

<FeaturePage feature={Feature.REPORTING}>
	{@render children()}
</FeaturePage>
