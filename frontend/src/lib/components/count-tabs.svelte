<script lang="ts" module>
	import { formatCount } from '$lib/utilities/numbers';
	export interface Tab {
		key: string;
		label: string;
		href?: string;
	}

	let opened: string | null = null;
</script>

<script lang="ts">
	import { goto } from '$app/navigation';
	import * as Tabs from '$lib/components/ui/tabs';
	import * as ScrollArea from '$lib/components/ui/scroll-area';
	import NewBadge from '$lib/components/new-badge.svelte';
	import { safeHref } from '$lib/utilities/links';

	interface Props {
		tabs: Tab[];
		value: string;
		counts?: Record<string, number | null | undefined> | null;
		capped?: Record<string, boolean> | null;
		unseen?: Record<string, number | null | undefined> | null;
		countClass?: (key: string, n: number) => string;
		onChange?: (key: string) => void;
	}

	let {
		tabs,
		value,
		counts = null,
		capped = null,
		unseen = null,
		countClass,
		onChange
	}: Props = $props();

	let linked = $derived(tabs.some((tab) => tab.href));

	function tone(key: string, n: number): string {
		return countClass?.(key, n) ?? 'text-muted-foreground';
	}

	function change(key: string) {
		const href = safeHref(tabs.find((tab) => tab.key === key)?.href);
		if (!href) {
			onChange?.(key);
			return;
		}
		opened = href;
		void goto(href, { keepFocus: true }).finally(() => {
			if (opened === href) opened = null;
		});
	}

	function refocus(node: HTMLAnchorElement) {
		if (opened && node.getAttribute('href') === opened) node.focus();
	}
</script>

{#snippet body(tab: Tab)}
	{tab.label}
	{#if counts}
		{@const n = counts[tab.key]}
		{#if n != null}
			<span class="text-xs tabular-nums {tone(tab.key, n)}">
				{formatCount(n)}{capped?.[tab.key] ? '+' : ''}
			</span>
		{/if}
	{/if}
	{#if unseen?.[tab.key]}
		<NewBadge count={unseen[tab.key]} />
	{/if}
{/snippet}

<Tabs.Root
	{value}
	activationMode={linked ? 'manual' : 'automatic'}
	onValueChange={(v) => v && change(v)}
	class="min-w-0 max-w-full self-end"
>
	<ScrollArea.Root orientation="horizontal" class="w-full">
		<Tabs.List variant="line" class="h-10 w-full justify-start">
			{#each tabs as tab (tab.key)}
				{#if tab.href}
					<Tabs.Trigger value={tab.key} class="flex-none px-3">
						{#snippet child({ props }: { props: Record<string, unknown> })}
							<a {...props} onclick={undefined} href={safeHref(tab.href)} {@attach refocus}>
								{@render body(tab)}
							</a>
						{/snippet}
					</Tabs.Trigger>
				{:else}
					<Tabs.Trigger value={tab.key} class="flex-none px-3">{@render body(tab)}</Tabs.Trigger>
				{/if}
			{/each}
		</Tabs.List>
	</ScrollArea.Root>
</Tabs.Root>
