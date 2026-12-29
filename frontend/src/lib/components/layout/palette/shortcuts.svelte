<script lang="ts">
	import * as Command from '$lib/components/ui/command';
	import { Kbd } from '$lib/components/ui/kbd';
	import { IS_MAC } from '$lib/utils';
	import { modes } from './modes';
	import { may } from '$lib/utilities/features';
	import { Feature } from '$lib/config/features';
	let { select, term }: { select: (prefix: string) => void; term: string } = $props();
	const shortcuts = $derived([
		['Toggle search', IS_MAC ? '⌘K' : 'Ctrl+K'],
		...(may(Feature.TOOLBOX) ? [['Open Toolbox', IS_MAC ? '⌘⇧K' : 'Ctrl+Shift+K']] : []),
		['Move selection', '↑ ↓'],
		['Open selection', 'Enter'],
		['Pin or unpin', IS_MAC ? '⌥P' : 'Alt+P'],
		['Close', 'Esc']
	]);
	function matches(label: string) {
		return label.toLowerCase().includes(term.toLowerCase());
	}
	const filters = $derived(modes.filter((m) => m.prefix !== '?' && matches(m.label)));
	const keys = $derived(shortcuts.filter((row) => matches(row.join(' '))));
</script>

{#if filters.length}
	<Command.Group heading="Search by type">
		{#each filters as mode (mode.prefix)}
			<Command.Item value={'mode:' + mode.prefix} onSelect={() => select(mode.prefix)}>
				<Kbd>{mode.prefix}</Kbd>{mode.label}
			</Command.Item>
		{/each}
	</Command.Group>
{/if}
{#if keys.length}
	<dl class="border-t px-4 py-2 text-sm">
		{#each keys as [label, key] (label)}
			<div class="flex items-center justify-between py-1">
				<dt>{label}</dt>
				<dd><Kbd>{key}</Kbd></dd>
			</div>
		{/each}
	</dl>
{:else if !filters.length}
	<p class="py-6 text-center text-sm text-muted-foreground">No shortcuts found</p>
{/if}
