<script lang="ts">
	import { IME_KEY_CODE } from '$lib/constants';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import Crosshair from '@lucide/svelte/icons/crosshair';
	import Square from '@lucide/svelte/icons/square';
	import * as InputGroup from '$lib/components/ui/input-group';
	import Hint from '$lib/components/hint.svelte';
	import { MAX_QUESTION_CHARS } from '$lib/config/ask';

	interface Props {
		text: string;
		scope: string;
		disabled: boolean;
		busy: boolean;
		placeholder: string;
		onSend: () => void;
		onStop: () => void;
	}

	let { text = $bindable(), scope, disabled, busy, placeholder, onSend, onStop }: Props = $props();
	let area = $state<HTMLTextAreaElement | null>(null);
	let ready = $derived(!disabled && !busy && text.trim().length > 0);

	export function focus() {
		area?.focus({ preventScroll: true });
	}

	function onKey(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== IME_KEY_CODE) {
			e.preventDefault();
			if (ready) onSend();
		}
	}
</script>

<InputGroup.Root
	class="rounded-2xl border-primary/35 bg-muted/50 shadow-sm focus-within:border-primary/70"
>
	<InputGroup.Textarea
		bind:ref={area}
		bind:value={text}
		rows={1}
		maxlength={MAX_QUESTION_CHARS}
		{placeholder}
		{disabled}
		onkeydown={onKey}
		aria-label="Question"
		class="max-h-[min(10rem,18dvh)] min-h-10 resize-none text-base sm:text-sm [@media(max-height:480px)]:pr-12"
	/>
	<InputGroup.Addon
		align="block-end"
		class="min-w-0 justify-between gap-3 px-3 pb-2.5 [@media(max-height:480px)]:absolute [@media(max-height:480px)]:right-2 [@media(max-height:480px)]:bottom-2 [@media(max-height:480px)]:w-auto [@media(max-height:480px)]:p-0"
	>
		<div
			class="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground [@media(max-height:480px)]:sr-only"
		>
			<Crosshair class="size-3.5 shrink-0" />
			<span class="truncate" title={scope}>{scope}</span>
		</div>
		{#if busy}
			<Hint text="Stop answering">
				{#snippet child(props)}
					<InputGroup.Button
						{...props}
						size="icon-sm"
						variant="outline"
						class="rounded-full"
						onclick={onStop}
						aria-label="Stop"
					>
						<Square />
					</InputGroup.Button>
				{/snippet}
			</Hint>
		{:else}
			<InputGroup.Button
				size="icon-sm"
				variant="default"
				class="rounded-full"
				disabled={!ready}
				onclick={onSend}
				aria-label="Send"
			>
				<ArrowUp />
			</InputGroup.Button>
		{/if}
	</InputGroup.Addon>
</InputGroup.Root>
