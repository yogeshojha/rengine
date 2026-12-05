<script lang="ts">
	import EyeIcon from '@lucide/svelte/icons/eye';
	import EyeOffIcon from '@lucide/svelte/icons/eye-off';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import { cn } from '$lib/utils';

	interface Props {
		id: string;
		value: string;
		autocomplete: 'current-password' | 'new-password' | 'off';
		noun?: string;
		placeholder?: string;
		mono?: boolean;
		class?: string;
		disabled?: boolean;
		invalid?: boolean;
		ref?: HTMLInputElement | null;
		onblur?: () => void;
		oninput?: () => void;
	}

	let {
		id,
		value = $bindable(),
		autocomplete,
		noun = 'password',
		placeholder,
		mono = false,
		class: className,
		disabled = false,
		invalid = false,
		ref = $bindable(null),
		onblur,
		oninput
	}: Props = $props();

	let shown = $state(false);
</script>

<div class="relative">
	<Input
		{id}
		type={shown ? 'text' : 'password'}
		{autocomplete}
		{placeholder}
		{disabled}
		spellcheck={false}
		aria-invalid={invalid ? true : undefined}
		class={cn('pr-10', mono && 'font-mono text-xs', className)}
		bind:ref
		bind:value
		{onblur}
		{oninput}
	/>
	<Button
		type="button"
		variant="ghost"
		size="icon"
		class="absolute top-1/2 right-1.5 size-7 -translate-y-1/2 text-muted-foreground"
		aria-label={shown ? `Hide ${noun}` : `Show ${noun}`}
		aria-pressed={shown}
		onclick={() => (shown = !shown)}
	>
		{#if shown}<EyeOffIcon class="size-4" />{:else}<EyeIcon class="size-4" />{/if}
	</Button>
</div>
