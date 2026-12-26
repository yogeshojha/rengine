<script lang="ts">
	import LayoutGrid from '@lucide/svelte/icons/layout-grid';
	import ArrowDownRight from '@lucide/svelte/icons/arrow-down-right';
	import * as Sheet from '$lib/components/ui/sheet';
	import { Button } from '$lib/components/ui/button';

	let { onBrowse, scope = 'scan' }: { onBrowse?: () => void; scope?: 'scan' | 'target' } = $props();
	let anchor: HTMLElement;
	let open = $state(false);
	let widgets = $state.raw<{ name: string; node: HTMLElement }[]>([]);
	let destination: HTMLElement | undefined;

	// Use the headings of mounted panels so optional and delayed widgets stay in sync.
	$effect(() => {
		if (!open) return;
		const root = anchor.closest('[data-scan-overview],[data-target-overview]');
		if (!root) return;
		function collect() {
			const nodes = root!.querySelectorAll<HTMLElement>('[data-widget], h2, h3');
			widgets = Array.from(nodes)
				.filter(
					(node) => node.getClientRects().length && !node.parentElement?.closest('[data-widget]')
				)
				.map((node) => ({
					name:
						node.querySelector('h2')?.innerText.trim() ||
						node.dataset.widget ||
						node.innerText.trim(),
					node
				}))
				.filter(({ name }) => name);
		}
		collect();
		const observer = new MutationObserver(collect);
		observer.observe(root, { childList: true, subtree: true });
		return () => observer.disconnect();
	});

	function jump(event: Event) {
		if (!destination) return;
		event.preventDefault();
		destination.scrollIntoView({ block: 'center' });
		if (!destination.hasAttribute('tabindex') && !destination.matches('button,a'))
			destination.tabIndex = -1;
		destination.focus({ preventScroll: true });
		destination = undefined;
	}
</script>

<span bind:this={anchor} class="ml-auto">
	<Button
		size="sm"
		variant="ghost"
		class="h-7 gap-1.5 px-2 text-xs text-muted-foreground"
		onclick={() => {
			onBrowse?.();
			open = true;
		}}><LayoutGrid />All widgets</Button
	>
</span>
<Sheet.Root bind:open>
	<Sheet.Content size="md" class="gap-0" onCloseAutoFocus={jump}>
		<Sheet.Header class="border-b">
			<Sheet.Title>All widgets</Sheet.Title>
			<Sheet.Description>Jump to a section of this {scope}.</Sheet.Description>
		</Sheet.Header>
		<nav
			aria-label={scope === 'scan' ? 'Scan widgets' : 'Target widgets'}
			class="grid min-h-0 auto-rows-min gap-2 overflow-y-auto p-4 sm:grid-cols-2"
		>
			{#each widgets as item (item.node)}
				<button
					class="flex items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-left text-sm hover:border-primary/50 hover:bg-muted"
					onclick={() => {
						destination = item.node;
						open = false;
					}}>{item.name}<ArrowDownRight class="size-3.5 shrink-0 text-muted-foreground" /></button
				>
			{/each}
		</nav>
	</Sheet.Content>
</Sheet.Root>
