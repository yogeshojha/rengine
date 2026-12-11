<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import { page } from '$app/state';
	import Hint from '$lib/components/hint.svelte';
	import { buttonVariants } from '$lib/components/ui/button';
	import { previousPage } from '$lib/stores/previous-page.svelte';
	import { cn } from '$lib/utils';

	interface Props {
		/** where the link goes when the page was opened directly, with no page before it */
		href: string;
		label: string;
		iconOnly?: boolean;
		class?: string;
	}

	let { href, label, iconOnly = false, class: className }: Props = $props();

	let previous = $derived(previousPage.of(page.url.pathname));
	let to = $derived(previous?.href ?? href);
	let name = $derived(previous?.label ?? label);
</script>

{#if iconOnly}
	<Hint text={name}>
		{#snippet child(props)}
			<a
				{...props}
				href={to}
				aria-label="Back to {name}"
				class={cn(buttonVariants({ variant: 'ghost', size: 'icon-sm' }), className)}
			>
				<ArrowLeft class="size-4" />
			</a>
		{/snippet}
	</Hint>
{:else}
	<a
		href={to}
		class={cn(
			'inline-flex min-h-6 w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground',
			className
		)}
	>
		<ArrowLeft class="size-3.5" />
		{name}
	</a>
{/if}
