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
		label?: string;
		name?: string;
		placeholder?: string;
		mono?: boolean;
		class?: string;
		disabled?: boolean;
		required?: boolean;
		invalid?: boolean;
		describedby?: string;
		ref?: HTMLInputElement | null;
		onblur?: () => void;
		oninput?: () => void;
		onkeydown?: (event: KeyboardEvent) => void;
		onkeyup?: (event: KeyboardEvent) => void;
	}

	let {
		id,
		value = $bindable(),
		autocomplete,
		noun = 'password',
		label,
		name,
		placeholder,
		mono = false,
		class: className,
		disabled = false,
		required = false,
		invalid = false,
		describedby,
		ref = $bindable(null),
		onblur,
		oninput,
		onkeydown,
		onkeyup
	}: Props = $props();

	let shown = $state(false);
</script>

<div class="relative">
	<Input
		{id}
		{name}
		type={shown ? 'text' : 'password'}
		{autocomplete}
		{placeholder}
		{disabled}
		{required}
		spellcheck={false}
		aria-label={label}
		aria-invalid={invalid ? true : undefined}
		aria-describedby={describedby}
		class={cn('pr-10', mono && 'font-mono text-xs', className)}
		bind:ref
		bind:value
		{onblur}
		{oninput}
		{onkeydown}
		{onkeyup}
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
