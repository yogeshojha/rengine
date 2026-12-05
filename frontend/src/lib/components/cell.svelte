<script lang="ts">
	import type { Snippet } from 'svelte';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import X from '@lucide/svelte/icons/x';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import CellSkeleton from '$lib/components/skeleton/cell-skeleton.svelte';
	import type { SkeletonShape } from '$lib/components/skeleton/shapes';
	import Hint from '$lib/components/hint.svelte';
	import { cn } from '$lib/utils';

	interface Props {
		id: string;
		title: string;
		description?: string;
		href?: string;
		hrefLabel?: string;
		hrefHint?: string;
		loading?: boolean;
		skeleton?: SkeletonShape;
		class?: string;
		bodyClass?: string;
		onHide?: () => void;
		tools?: Snippet;
		children: Snippet;
		footer?: Snippet;
	}

	let {
		id,
		title,
		description,
		href,
		hrefLabel = 'Open',
		hrefHint,
		loading = false,
		skeleton = 'text',
		class: className = '',
		bodyClass = '',
		onHide,
		tools,
		children,
		footer
	}: Props = $props();
</script>

{#snippet link(props: Record<string, unknown>)}
	<a
		{...props}
		{href}
		class="-mx-1 -my-1 flex min-h-6 items-center gap-1 rounded-sm px-1 text-xs text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
	>
		{hrefLabel}
		<ArrowUpRight class="size-3" />
	</a>
{/snippet}

<section
	class="group/cell -mr-px -mb-px flex min-w-0 flex-col border-r border-b bg-card {className}"
	data-widget={id}
>
	<div class="flex items-start justify-between gap-3 px-4 pt-3.5">
		<!-- the end padding is where the hover-revealed Hide button lands -->
		<div class={['flex min-w-0 flex-col gap-0.5', onHide && 'pe-4']}>
			<h2 class="text-sm leading-5 font-semibold">{title}</h2>
			{#if description}
				<p class="text-xs text-muted-foreground">{description}</p>
			{/if}
		</div>
		<div class="relative flex shrink-0 items-center gap-2">
			{#if tools}{@render tools()}{/if}
			{#if href && hrefHint}
				<Hint text={hrefHint}>
					{#snippet child(props)}
						{@render link(props)}
					{/snippet}
				</Hint>
			{:else if href}
				{@render link({})}
			{/if}
			{#if onHide}
				<Hint text="Hide">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon-xs"
							class={cn(
								'text-muted-foreground opacity-0 group-hover/cell:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100',
								// out of flow
								(href || tools) && 'absolute top-1/2 right-full me-1 -translate-y-1/2'
							)}
							aria-label="Hide {title}"
							onclick={onHide}
						>
							<X class="size-3.5" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
		</div>
	</div>
	{#if loading}
		<div class="flex min-h-0 flex-1 flex-col px-4 pt-3 pb-4 {bodyClass}">
			<CellSkeleton shape={skeleton} />
		</div>
	{:else}
		<div class="flex min-h-0 flex-1 flex-col gap-3 px-4 pt-3 pb-4 {bodyClass}">
			{@render children()}
		</div>
	{/if}
	{#if footer}
		<div
			class="mt-auto flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t px-4 py-2 text-xs text-muted-foreground"
		>
			{#if loading}
				<Skeleton class="h-3 w-24" />
			{:else}
				{@render footer()}
			{/if}
		</div>
	{/if}
</section>
