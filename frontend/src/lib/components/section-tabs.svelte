<script lang="ts" module>
	import type { IconComponent } from '$lib/config/icons';

	export interface SectionTab {
		value: string;
		label: string;
		icon: IconComponent;
		count?: number | null;
		capped?: boolean;
	}
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import * as Tooltip from '$lib/components/ui/tooltip/index.js';
	import { Kbd } from '$lib/components/ui/kbd/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { cappedCount } from '$lib/utilities/strings';

	interface Props {
		tabs: SectionTab[];
		actions?: Snippet | null;
		active?: string;
		fill?: boolean;
		shortcuts?: boolean;
	}

	let { tabs, actions, active, fill = false, shortcuts = false }: Props = $props();

	let viewport = $state<HTMLElement | null>(null);
	let scrolled = $state(false);

	function reveal(view: HTMLElement) {
		const tab = view.querySelector<HTMLElement>('[role=tab][data-state=active]');
		if (!tab) return;
		const fade = 1.5 * parseFloat(getComputedStyle(document.documentElement).fontSize);
		const t = tab.getBoundingClientRect();
		const v = view.getBoundingClientRect();
		if (t.right > v.right - fade) view.scrollLeft += t.right - (v.right - fade);
		else if (t.left < v.left + fade) view.scrollLeft -= v.left + fade - t.left;
	}

	$effect(() => {
		const view = viewport;
		const list = view?.querySelector('[role=tablist]');
		if (!fill || !view || !list) return;
		const sync = () => (scrolled = view.scrollLeft > 0);
		sync();
		view.addEventListener('scroll', sync, { passive: true });
		const resize = new ResizeObserver(() => reveal(view));
		resize.observe(list);
		return () => {
			view.removeEventListener('scroll', sync);
			resize.disconnect();
		};
	});

	$effect(() => {
		void active;
		const view = viewport;
		if (!fill || !view) return;
		const frame = requestAnimationFrame(() => reveal(view));
		return () => cancelAnimationFrame(frame);
	});
</script>

{#snippet body(tab: SectionTab)}
	<tab.icon class="size-4" />
	{tab.label}
	{#if tab.count}
		<span class="text-xs text-muted-foreground tabular-nums">
			{cappedCount(tab.count, tab.capped)}
		</span>
	{/if}
{/snippet}

{#snippet list(klass: string)}
	<Tabs.List variant="line" class="h-10 w-max justify-start {klass}">
		{#each tabs as tab, i (tab.value)}
			{#if shortcuts && i < 9}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<Tabs.Trigger {...props} value={tab.value} class="flex-none px-3">
								{@render body(tab)}
							</Tabs.Trigger>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content side="bottom" class="flex items-center gap-1.5">
						{tab.label}
						<Kbd>{i + 1}</Kbd>
					</Tooltip.Content>
				</Tooltip.Root>
			{:else}
				<Tabs.Trigger value={tab.value} class="flex-none px-3">{@render body(tab)}</Tabs.Trigger>
			{/if}
		{/each}
	</Tabs.List>
{/snippet}

{#if fill}
	<ScrollArea
		orientation="horizontal"
		bind:viewportRef={viewport}
		class="min-w-0 flex-1 mask-r-from-[calc(100%-1.5rem)] {scrolled
			? 'mask-l-from-[calc(100%-1.5rem)]'
			: ''}"
		scrollbarXClasses="h-1"
	>
		{@render list('pr-6')}
	</ScrollArea>
{:else}
	<div class="flex flex-wrap items-center justify-between gap-3 border-b">
		<ScrollArea orientation="horizontal" class="w-full max-w-full self-end sm:w-fit">
			{@render list('')}
		</ScrollArea>
		{#if actions}
			<div class="flex items-center gap-2">{@render actions()}</div>
		{/if}
	</div>
{/if}
