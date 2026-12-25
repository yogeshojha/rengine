<script lang="ts">
	import { shortcuts, type Shortcut } from './shortcuts';

	import DashboardAsk from '$lib/components/ask/dashboard-ask.svelte';
	import { Button } from '$lib/components/ui/button';
	import { useScopedRoutes } from '../scope-links';
	let { keys, maximize }: { keys: string[]; maximize: (key: Shortcut) => void } = $props();
	const routes = useScopedRoutes();
</script>

<div class="shortcuts">
	<DashboardAsk scope={routes.scope} />
	{#each shortcuts as item (item.key)}
		{#if keys.includes(item.key)}
			<Button
				variant="ghost"
				size="sm"
				class="shortcut"
				aria-haspopup="dialog"
				onclick={() => maximize(item.key)}
			>
				<item.icon class="size-4" />{item.label}
			</Button>
		{/if}
	{/each}
</div>

<style>
	.shortcuts:not(:empty) {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px;
		margin: 0 0 18px;
	}
	.shortcuts :global(button.ask-composer) {
		flex: 1 1 18rem;
	}
	.shortcuts :global(button.shortcut) {
		font-size: var(--text-sm);
		color: var(--mid);
		padding: 0 10px;
	}
	.shortcuts :global(button.shortcut:hover) {
		color: var(--blue);
	}
	@media (max-width: 800px) {
		.shortcuts :global(button.ask-composer) {
			flex-basis: 100%;
		}
		.shortcuts :global(button.shortcut) {
			font-size: var(--text-xs);
			padding: 0 5px;
			gap: 5px;
		}
	}
</style>
