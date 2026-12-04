<script lang="ts">
	import type { Snippet } from 'svelte';
	import LockIcon from '@lucide/svelte/icons/lock';
	import EmptyState from '$lib/components/empty-state.svelte';
	import type { FeatureNeed } from '$lib/utilities/feature-access';
	import { denied } from '$lib/utilities/features';

	let { feature, children }: { feature: FeatureNeed; children: Snippet } = $props();

	const refused = $derived(denied(feature));
</script>

{#if refused}
	<EmptyState icon={LockIcon} title={refused.title} description={refused.description} />
{:else}
	{@render children()}
{/if}
