<script lang="ts">
	import Pin from '@lucide/svelte/icons/pin';
	import * as Command from '$lib/components/ui/command';
	import { Button } from '$lib/components/ui/button';
	import type { PaletteCommand } from '$lib/config/command-palette';

	let {
		command,
		pinned,
		onChoose,
		onPin
	}: {
		command: PaletteCommand;
		pinned: boolean;
		onChoose: (command: PaletteCommand) => void;
		onPin?: (command: PaletteCommand) => void;
	} = $props();
</script>

<div class="group/row relative">
	<Command.Item value={command.id} class={onPin ? 'pe-10!' : ''} onSelect={() => onChoose(command)}>
		<command.icon class="size-4! shrink-0" />
		<span class="truncate">{command.label}</span>
		{#if command.hint}
			<span class="ms-auto max-w-[50%] truncate ps-1 text-xs text-muted-foreground tabular-nums"
				>{command.hint}</span
			>
		{/if}
	</Command.Item>
	{#if onPin}
		<Button
			variant="ghost"
			size="icon-sm"
			tabindex={-1}
			aria-pressed={pinned}
			aria-label={(pinned ? 'Unpin ' : 'Pin ') + command.label}
			title={pinned ? 'Unpin' : 'Pin to top'}
			class="absolute end-0.5 top-1/2 size-8 -translate-y-1/2 text-muted-foreground hover:text-foreground {pinned
				? ''
				: 'sm:pointer-fine:opacity-0 group-hover/row:opacity-100! group-has-[[aria-selected=true]]/row:opacity-100!'}"
			onclick={() => onPin?.(command)}
		>
			<Pin class={pinned ? 'size-3.5 fill-current' : 'size-3.5'} />
		</Button>
	{/if}
</div>
