<script lang="ts">
	import { IME_KEY_CODE } from '$lib/constants';
	import type { Snippet } from 'svelte';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import Brain from '@lucide/svelte/icons/brain';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import Square from '@lucide/svelte/icons/square';
	import X from '@lucide/svelte/icons/x';
	import { Button } from '$lib/components/ui/button';
	import Zap from '@lucide/svelte/icons/zap';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import * as InputGroup from '$lib/components/ui/input-group';
	import Hint from '$lib/components/hint.svelte';
	import { ABOUT_SEPARATOR, BLOCK_ID, MAX_QUESTION_CHARS } from '$lib/config/ask';
	import { surfaceSpec } from '$lib/config/surface';
	import { cn } from '$lib/utils.js';

	export interface About {
		id: string;
		label: string;
	}

	interface Props {
		about?: About | null;
		intelligent?: boolean;
		modes?: boolean;
		disabled?: boolean;
		busy?: boolean;
		hero?: boolean;
		placeholder?: string;
		leading?: Snippet;
		sendable?: boolean;
		onClearAbout?: () => void;
		onIntelligent?: (on: boolean) => void;
		onSend: (text: string) => void;
		onStop?: () => void;
	}

	let {
		about = null,
		intelligent = false,
		modes = true,
		disabled = false,
		busy = false,
		hero = false,
		placeholder = 'Ask about web assets, findings, endpoints and services',
		leading,
		sendable = true,
		onClearAbout,
		onIntelligent,
		onSend,
		onStop
	}: Props = $props();

	let text = $state('');

	function aboutNoun(value: string): string {
		const noun = surfaceSpec(value.split(ABOUT_SEPARATOR, 1)[0])?.noun ?? 'row';
		return noun.charAt(0).toUpperCase() + noun.slice(1);
	}
	let area = $state<HTMLTextAreaElement | null>(null);
	let ready = $derived(sendable && !disabled && !busy && text.trim().length > 0);

	export function focus() {
		area?.focus();
	}

	export function value(): string {
		return text;
	}

	export function fill(value: string) {
		text = value;
		queueMicrotask(() => {
			area?.focus();
			area?.setSelectionRange(value.length, value.length);
		});
	}

	function send() {
		if (!ready) return;
		onSend(text.trim());
		text = '';
	}

	function onKey(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== IME_KEY_CODE) {
			e.preventDefault();
			send();
		}
	}
</script>

<InputGroup.Root
	class={cn(
		'rounded-2xl bg-card/95 shadow-sm backdrop-blur transition-[translate,box-shadow] duration-200 ease-out has-[textarea:focus-visible]:border-ring has-[textarea:focus]:shadow-md motion-safe:has-[textarea:focus]:-translate-y-0.5 dark:bg-card/95',
		hero &&
			'border-primary/40 shadow-lg shadow-primary/5 has-[[data-slot=input-group-control]:focus-visible]:ring-primary/10 has-[[data-slot=input-group-control]:focus-visible]:border-primary/65'
	)}
>
	<InputGroup.Textarea
		bind:ref={area}
		bind:value={text}
		rows={hero ? 2 : 1}
		maxlength={MAX_QUESTION_CHARS}
		{placeholder}
		{disabled}
		onkeydown={onKey}
		aria-label="Question"
		class={cn(
			'max-h-48 resize-none',
			hero ? 'min-h-20 px-4 pt-4 text-base md:px-5 md:text-base' : 'min-h-10 text-sm'
		)}
	/>
	<InputGroup.Addon
		align="block-end"
		class={cn(
			'flex-wrap gap-2 px-3 pb-2.5',
			hero && 'sm:px-4 sm:pb-3.5 @max-2xl/ask:grid @max-2xl/ask:grid-cols-[minmax(0,1fr)_auto]'
		)}
	>
		{@render leading?.()}
		{#if about}
			<span
				class="inline-flex h-7 max-w-[22rem] min-w-0 items-center gap-1.5 rounded-md border border-primary/25 bg-primary/5 pr-1 pl-2 text-xs text-primary"
			>
				<Sparkles class="size-3 shrink-0" />
				{#if BLOCK_ID.test(about.id)}
					<span class="shrink-0 font-mono font-semibold">{about.id}</span>
				{:else}
					<span class="shrink-0 font-semibold">{aboutNoun(about.id)}</span>
				{/if}
				<span class="truncate text-foreground/80">{about.label}</span>
				{#if onClearAbout}
					<Button
						variant="ghost"
						size="icon-xs"
						class="text-muted-foreground hover:bg-primary/10"
						onclick={onClearAbout}
						aria-label="Ask about assets in scope"
					>
						<X class="size-3" />
					</Button>
				{/if}
			</span>
		{/if}
		<div class="ml-auto flex items-center gap-2">
			{#if modes}
				<DropdownMenu.Root>
					<DropdownMenu.Trigger>
						{#snippet child({ props })}
							<Button
								{...props}
								disabled={disabled || busy}
								variant="ghost"
								size="sm"
								class={cn('text-xs text-muted-foreground', intelligent && 'text-primary')}
							>
								{#if intelligent}<Brain class="hidden size-3.5 sm:block" /> Cross-check{:else}<Zap
										class="hidden size-3.5 sm:block"
									/> Quick answer{/if}
								<ChevronDown class="size-3.5" />
							</Button>
						{/snippet}
					</DropdownMenu.Trigger>
					<DropdownMenu.Content align="end" class="w-64">
						<DropdownMenu.RadioGroup
							value={intelligent ? 'check' : 'quick'}
							onValueChange={(value) => onIntelligent?.(value === 'check')}
						>
							<DropdownMenu.RadioItem value="quick">
								<span
									>Quick answer<span class="block text-xs text-muted-foreground"
										>Answer from recorded results.</span
									></span
								>
							</DropdownMenu.RadioItem>
							<DropdownMenu.RadioItem value="check">
								<span
									>Cross-check<span class="block text-xs text-muted-foreground"
										>Additional verification and follow-up suggestions. Uses more AI tokens.</span
									></span
								>
							</DropdownMenu.RadioItem>
						</DropdownMenu.RadioGroup>
					</DropdownMenu.Content>
				</DropdownMenu.Root>
			{/if}
			{#if busy}
				<Hint text="Discards the answer">
					{#snippet child(props)}
						<InputGroup.Button
							{...props}
							size="icon-sm"
							variant="outline"
							class="rounded-full"
							onclick={() => onStop?.()}
							aria-label="Stop"
						>
							<Square class="size-3" />
						</InputGroup.Button>
					{/snippet}
				</Hint>
			{:else}
				<InputGroup.Button
					size="icon-sm"
					variant="default"
					class="rounded-full"
					disabled={!ready}
					onclick={send}
					aria-label="Ask"
				>
					<ArrowUp />
				</InputGroup.Button>
			{/if}
		</div>
	</InputGroup.Addon>
</InputGroup.Root>
