<script lang="ts">
	import { goto } from '$app/navigation';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import { Button } from '$lib/components/ui/button';
	import { Feature } from '$lib/config/features';
	import { ROUTES } from '$lib/config/routes';
	import { scopeToParams } from '$lib/utilities/dashboard-scope';
	import { may } from '$lib/utilities/features';
	import { isScoped, type TargetScope } from '$lib/utilities/surface-scope';
	import { morph } from '$lib/utilities/view-transition';

	let { scope }: { scope: TargetScope } = $props();

	function open() {
		const params = scopeToParams(new URLSearchParams(), scope);
		void morph(() => goto(ROUTES.ask({ scope: params })));
	}
</script>

{#if may(Feature.AI)}
	<Button variant="outline" class="ask-composer" onclick={open}>
		<Sparkles class="size-4 text-primary" />
		<span
			>Ask a question<span class="context"
				>{isScoped(scope) ? ' about these targets' : ' about this project'}</span
			></span
		>
		<ArrowUpRight class="ml-auto size-4 text-muted-foreground" />
	</Button>
{/if}

<style>
	:global(button.ask-composer[data-slot='button']) {
		width: 100%;
		min-width: 0;
		height: 40px;
		padding: 0 14px;
		border-radius: 10px;
		font-size: var(--text-sm);
		background: var(--card);
		box-shadow: none;
	}
	:global(button.ask-composer[data-slot='button']:hover) {
		border-color: var(--ring);
		color: var(--primary);
	}
	.context {
		font-weight: 400;
		color: var(--muted-foreground);
	}
	@media (max-width: 640px) {
		.context {
			display: none;
		}
	}
</style>
