<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLAttributes } from 'svelte/elements';
	import { formatCount } from '$lib/utilities/numbers';
	import { cn } from '$lib/utils';

	interface Props extends Omit<HTMLAttributes<HTMLElement>, 'class'> {
		label: string;
		value?: number | string | null;
		caption?: string | null;
		size?: 'lg' | 'sm';
		boxed?: boolean;
		flush?: boolean;
		tone?: string;
		numberClass?: string;
		dot?: string | null;
		dotClass?: string;
		ring?: boolean;
		href?: string | null;
		pressed?: boolean;
		class?: string;
		number?: Snippet;
		sub?: Snippet;
		children?: Snippet;
	}

	let {
		label,
		value,
		caption,
		size = 'lg',
		boxed = false,
		flush = false,
		tone = '',
		numberClass = '',
		dot,
		dotClass,
		ring = false,
		href,
		pressed,
		class: className = '',
		number,
		sub,
		children,
		onclick,
		...rest
	}: Props = $props();

	let tag = $derived(href ? 'a' : onclick ? 'button' : 'div');
	let shown = $derived(
		value == null ? '—' : typeof value === 'number' ? formatCount(value) : value
	);
	let attrs = $derived(
		tag === 'a'
			? { href: href ?? undefined }
			: tag === 'button'
				? { type: 'button' as const, 'aria-pressed': pressed }
				: {}
	);
	let quiet = $derived(value == null || value === 0 || value === '—');
</script>

<svelte:element
	this={tag}
	{...attrs}
	{onclick}
	{...rest}
	class={cn(
		'group/stat flex min-w-0 flex-col items-start gap-0.5 text-left',
		boxed && 'rounded-lg border bg-muted/20 px-2.5 py-2',
		tag !== 'div' &&
			'transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
		tag !== 'div' && !boxed && !flush && '-mx-2 -my-1 rounded-md px-2 py-1 hover:bg-muted/50',
		tag !== 'div' && flush && 'hover:bg-muted/40 focus-visible:ring-inset',
		tag !== 'div' && boxed && 'hover:border-foreground/30 hover:bg-muted/40',
		className
	)}
>
	<span
		class="flex max-w-full min-w-0 items-start gap-1.5 text-2xs leading-4 tracking-wide text-muted-foreground uppercase"
	>
		{#if ring}
			<span class="flex h-4 shrink-0 items-center">
				<span class="size-2 rounded-full border-[1.5px] border-destructive"></span>
			</span>
		{:else if dot || dotClass}
			<span class="flex h-4 shrink-0 items-center">
				<span
					class="size-2 rounded-full {dotClass ?? ''}"
					style={dot ? `background:${dot}` : undefined}
				></span>
			</span>
		{/if}
		<span class="min-w-0 wrap-break-word">{label}</span>
	</span>
	<span
		class={cn(
			'flex max-w-full min-w-0 items-center gap-2 font-semibold tabular-nums',
			size === 'lg' ? 'min-h-8 text-2xl leading-8' : 'min-h-6 text-lg leading-6',
			quiet && !number ? 'text-muted-foreground' : tone,
			pressed && 'underline decoration-2 underline-offset-4',
			numberClass
		)}
	>
		{#if number}{@render number()}{:else}{shown}{/if}
	</span>
	{#if sub}
		<span class="flex max-w-full min-w-0 items-start gap-1.5 text-xs text-muted-foreground">
			{@render sub()}
		</span>
	{:else if caption}
		<span class="max-w-full text-xs wrap-anywhere text-muted-foreground">{caption}</span>
	{/if}
	{#if children}{@render children()}{/if}
</svelte:element>
