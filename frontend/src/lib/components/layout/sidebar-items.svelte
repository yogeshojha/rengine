<script lang="ts">
	import { Switch } from '$lib/components/ui/switch/index.js';
	import { LOCKED_NAV_ITEMS, useSidebarNav } from './sidebar-nav.svelte';
	import type { NavGroup } from './nav-main.svelte';
	import { sidebarLayout } from '$lib/stores/sidebar-layout.svelte';
	import { cn } from '$lib/utils';
	import { untrack } from 'svelte';

	const FOOTER_LABEL = 'Bottom';

	const nav = useSidebarNav();

	$effect(() => {
		untrack(() => sidebarLayout.load());
	});

	const columns = $derived([nav.all.slice(0, 2), nav.all.slice(2)]);
	const footer = $derived(nav.all.at(-1));
</script>

{#snippet group(g: NavGroup, first: boolean)}
	<div class={cn('flex flex-col', !first && 'mt-3 border-t pt-3')}>
		{#if g.label || g === footer}
			<p
				class="flex h-7 items-center px-2 text-2xs font-semibold tracking-wide text-muted-foreground uppercase"
			>
				{g.label ?? FOOTER_LABEL}
			</p>
		{/if}
		{#each g.items as item (item.id)}
			{@const locked = LOCKED_NAV_ITEMS.includes(item.id)}
			{@const shown = !sidebarLayout.hidden(item.id)}
			<label
				for={locked ? undefined : `nav-${item.id}`}
				class={cn(
					'flex h-9 items-center gap-2.5 rounded-md px-2 text-sm',
					!locked && 'cursor-pointer hover:bg-muted/60'
				)}
			>
				{#if item.icon}
					<item.icon class={cn('size-4 shrink-0', !shown && 'text-muted-foreground')} />
				{/if}
				<span class={cn('min-w-0 flex-1 truncate', !shown && 'text-muted-foreground')}>
					{item.title}
				</span>
				{#if locked}
					<span class="text-2xs text-muted-foreground">Required</span>
				{:else}
					<Switch
						id="nav-{item.id}"
						checked={shown}
						onCheckedChange={(v) => sidebarLayout.set(item.id, v)}
					/>
				{/if}
			</label>
			{#each item.items ?? [] as child (child.id)}
				{@const childShown = shown && !sidebarLayout.hidden(child.id)}
				<label
					for="nav-{child.id}"
					class={cn(
						'ms-6.5 flex h-8 items-center gap-2.5 rounded-md px-2 text-sm',
						shown ? 'cursor-pointer hover:bg-muted/60' : 'opacity-50'
					)}
				>
					<span class={cn('min-w-0 flex-1 truncate', !childShown && 'text-muted-foreground')}>
						{child.title}
					</span>
					<Switch
						id="nav-{child.id}"
						checked={childShown}
						disabled={!shown}
						onCheckedChange={(v) => sidebarLayout.set(child.id, v)}
					/>
				</label>
			{/each}
		{/each}
	</div>
{/snippet}

<div class="grid gap-x-10 gap-y-3 sm:grid-cols-2">
	{#each columns as column, c (c)}
		<div class="flex min-w-0 flex-col">
			{#each column as g, i (g.label ?? `group-${c}-${i}`)}
				{@render group(g, i === 0)}
			{/each}
		</div>
	{/each}
</div>
