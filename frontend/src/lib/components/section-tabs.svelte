<script lang="ts" module>
	import type { IconComponent } from '$lib/config/icons';

	export interface SectionTab {
		value: string;
		label: string;
		icon: IconComponent;
		count?: number | null;
	}
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';

	interface Props {
		tabs: SectionTab[];
		actions?: Snippet | null;
	}

	let { tabs, actions }: Props = $props();
</script>

<div class="flex flex-wrap items-center justify-between gap-3 border-b">
	<ScrollArea orientation="horizontal" class="w-full max-w-full self-end sm:w-fit">
		<Tabs.List variant="line" class="h-10 w-max justify-start">
			{#each tabs as tab (tab.value)}
				<Tabs.Trigger value={tab.value} class="flex-none px-3">
					<tab.icon class="size-4" />
					{tab.label}
					{#if tab.count}
						<span class="text-xs text-muted-foreground tabular-nums">{tab.count}</span>
					{/if}
				</Tabs.Trigger>
			{/each}
		</Tabs.List>
	</ScrollArea>
	{#if actions}
		<div class="flex items-center gap-2">{@render actions()}</div>
	{/if}
</div>
