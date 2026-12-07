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
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import * as Tooltip from '$lib/components/ui/tooltip/index.js';
	import { Kbd } from '$lib/components/ui/kbd/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { cappedCount } from '$lib/utilities/strings';

	interface Props {
		tabs: SectionTab[];
		actions?: Snippet | null;
		fill?: boolean;
		shortcuts?: boolean;
	}

	let { tabs, actions, fill = false, shortcuts = false }: Props = $props();

	const FADE_REM = 2;
	const FADE_BEFORE = 'mask-l-from-[calc(100%-2rem)] mask-l-to-[calc(100%-1.25rem)]';
	const FADE_AFTER = 'mask-r-from-[calc(100%-2rem)] mask-r-to-[calc(100%-1.25rem)]';

	let viewport = $state<HTMLElement | null>(null);
	let before = $state(false);
	let after = $state(false);

	function measure(view: HTMLElement) {
		const fade = FADE_REM * parseFloat(getComputedStyle(document.documentElement).fontSize);
		const box = view.getBoundingClientRect();
		const triggers = [...view.querySelectorAll<HTMLElement>('[role=tab]')];
		return {
			start: box.left + fade,
			end: box.right - fade,
			rects: triggers.map((t) => t.getBoundingClientRect()),
			active: triggers.findIndex((t) => t.dataset.state === 'active')
		};
	}

	function endAt(view: HTMLElement, last: number, m: ReturnType<typeof measure>) {
		const { start, end, rects } = m;
		let first = last;
		while (first > 0 && rects[last].right - rects[first - 1].left <= end - start) first -= 1;
		view.scrollLeft += rects[first].left - start;
	}

	function reveal(view: HTMLElement) {
		const m = measure(view);
		const tab = m.rects[m.active];
		if (!tab) return;
		if (tab.right > m.end + 1) endAt(view, m.active, m);
		else if (tab.left < m.start - 1) view.scrollLeft += tab.left - m.start;
	}

	function page(dir: 1 | -1) {
		const view = viewport;
		if (!view) return;
		const m = measure(view);
		const { start, end, rects } = m;
		if (dir < 0) {
			const cut = rects.findLastIndex((t) => t.left < start - 1);
			if (cut >= 0) endAt(view, cut, m);
			return;
		}
		const cut = rects.find((t) => t.right > end + 1);
		if (cut) view.scrollLeft += cut.left - start > 1 ? cut.left - start : end - start;
	}

	$effect(() => {
		const view = viewport;
		const list = view?.querySelector('[role=tablist]');
		if (!view || !list) return;
		const sync = () => {
			before = view.scrollLeft > 1;
			after = view.scrollLeft + view.clientWidth < view.scrollWidth - 1;
		};
		const settle = () => {
			reveal(view);
			sync();
		};
		view.addEventListener('scroll', sync, { passive: true });
		const resize = new ResizeObserver(settle);
		resize.observe(view);
		resize.observe(list);
		const activated = new MutationObserver((records) => {
			if (records.some((r) => (r.target as HTMLElement).dataset.state === 'active')) reveal(view);
		});
		activated.observe(list, { subtree: true, attributeFilter: ['data-state'] });
		return () => {
			view.removeEventListener('scroll', sync);
			resize.disconnect();
			activated.disconnect();
		};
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

{#snippet list()}
	<Tabs.List variant="line" class="h-10 w-max justify-start">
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

{#snippet pager(dir: 1 | -1)}
	<Button
		variant="ghost"
		size="icon-xs"
		tabindex={-1}
		class="absolute top-1/2 -translate-y-1/2 text-muted-foreground {dir > 0 ? 'right-0' : 'left-0'}"
		aria-label={dir > 0 ? 'Next tabs' : 'Previous tabs'}
		onclick={() => page(dir)}
	>
		{#if dir > 0}
			<ChevronRight class="size-4" />
		{:else}
			<ChevronLeft class="size-4" />
		{/if}
	</Button>
{/snippet}

{#snippet strip(klass: string, bar: string)}
	<div class="relative min-w-0 {klass}">
		<ScrollArea
			orientation="horizontal"
			bind:viewportRef={viewport}
			class="{before ? FADE_BEFORE : ''} {after ? FADE_AFTER : ''}"
			scrollbarXClasses={bar}
		>
			{@render list()}
		</ScrollArea>
		{#if before}
			{@render pager(-1)}
		{/if}
		{#if after}
			{@render pager(1)}
		{/if}
	</div>
{/snippet}

{#if fill}
	{@render strip('flex-1', 'h-1')}
{:else}
	<div class="flex flex-wrap items-center justify-between gap-3 border-b">
		{@render strip('w-full max-w-full self-end sm:w-fit', '')}
		{#if actions}
			<div class="flex items-center gap-2">{@render actions()}</div>
		{/if}
	</div>
{/if}
