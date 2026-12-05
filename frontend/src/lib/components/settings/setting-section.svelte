<script lang="ts">
	import type { Snippet } from 'svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import { cn } from '$lib/utils';

	interface Props {
		title: string;
		id?: string;
		class?: string;
		aside?: Snippet;
		children: Snippet;
	}

	let { title, id, class: className, aside, children }: Props = $props();
</script>

<section {id} class={cn('scroll-mt-20 border-t first:border-t-0', className)}>
	<div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 pt-4 pb-2">
		<SectionHead {title} level={2} />
		{#if aside}
			<div class="flex items-center gap-3 text-xs text-muted-foreground">{@render aside()}</div>
		{/if}
	</div>
	<div class="[&>*:first-child]:border-t-0">
		{@render children()}
	</div>
</section>
