<script lang="ts">
	import type { Snippet } from 'svelte';
	import Hint from '$lib/components/hint.svelte';
	import type { FeatureNeed } from '$lib/utilities/feature-access';
	import { refusal } from '$lib/utilities/features';

	interface Props {
		feature: FeatureNeed;
		/** hint shown while the account holds the feature */
		hint?: string | null;
		side?: 'top' | 'right' | 'bottom' | 'left';
		class?: string;
		children: Snippet<[{ denied: boolean; props: Record<string, unknown> }]>;
	}

	let {
		feature,
		hint = null,
		side = 'top',
		class: className = 'inline-flex',
		children
	}: Props = $props();

	const reason = $derived(refusal(feature));
</script>

{#if reason}
	<Hint text={reason} {side}>
		{#snippet child(props)}
			<span {...props} class={className}>
				{@render children({ denied: true, props: {} })}
				<span class="sr-only">{reason}</span>
			</span>
		{/snippet}
	</Hint>
{:else}
	<Hint text={hint} {side}>
		{#snippet child(props)}
			{@render children({ denied: false, props })}
		{/snippet}
	</Hint>
{/if}
