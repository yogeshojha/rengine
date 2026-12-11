<script lang="ts">
	import type { Snippet } from 'svelte';
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import { Badge } from '$lib/components/ui/badge/index.js';
	import { externalHref } from '$lib/utilities/links';
	import { cn } from '$lib/utils';

	interface Props {
		label: string;
		badge?: string;
		docs?: string | null;
		help?: string;
		error?: string | null;
		for?: string;
		class?: string;
		children: Snippet;
	}

	let {
		label,
		badge,
		docs,
		help,
		error,
		for: target,
		class: className,
		children
	}: Props = $props();
</script>

<div
	class={cn(
		'grid grid-cols-1 gap-2 border-t border-border/60 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-6',
		className
	)}
>
	<div class="flex min-w-0 flex-col gap-0.5">
		<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
			{#if target}
				<label for={target} class="text-sm leading-5 font-medium">{label}</label>
			{:else}
				<span class="text-sm leading-5 font-medium">{label}</span>
			{/if}
			{#if docs}
				<a
					href={externalHref(docs)}
					target="_blank"
					rel="noopener noreferrer"
					class="hit-24 text-muted-foreground transition-colors hover:text-foreground"
					aria-label="{label} documentation"
				>
					<ExternalLinkIcon class="size-3" />
				</a>
			{/if}
			{#if badge}
				<Badge variant="secondary" class="h-5 px-1.5 text-2xs">{badge}</Badge>
			{/if}
		</span>
		{#if help}
			<span class="text-xs text-muted-foreground">{help}</span>
		{/if}
		{#if error}
			<span class="text-xs wrap-anywhere text-destructive">{error}</span>
		{/if}
	</div>
	<div class="flex min-h-8 min-w-0 items-center gap-2 sm:justify-end">
		{@render children()}
	</div>
</div>
