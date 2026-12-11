<script lang="ts" module>
	export interface ChoiceOption<T extends string = string> {
		value: T;
		label: string;
		help?: string;
	}
</script>

<script lang="ts" generics="T extends string">
	import { Label } from '$lib/components/ui/label/index.js';
	import * as RadioGroup from '$lib/components/ui/radio-group/index.js';

	interface Props {
		label: string;
		value: T;
		options: ChoiceOption<T>[];
		disabled?: boolean;
		onChange: (value: T) => void;
	}

	let { label, value, options, disabled = false, onChange }: Props = $props();
</script>

<RadioGroup.Root
	{value}
	{disabled}
	aria-label={label}
	onValueChange={(v) => v && onChange(v as T)}
	class="gap-0 [&:first-child>*:first-child]:border-t-0"
>
	{#each options as option (option.value)}
		<Label
			class="flex cursor-pointer items-start gap-3 border-t border-border/60 px-4 py-3 leading-5 font-normal transition-colors hover:bg-muted/40 data-[active=true]:bg-muted/50"
			data-active={value === option.value}
		>
			<span class="flex h-5 shrink-0 items-center"><RadioGroup.Item value={option.value} /></span>
			<span class="flex min-w-0 flex-col gap-0.5">
				<span class="text-sm leading-5 font-medium">{option.label}</span>
				{#if option.help}
					<span class="text-xs text-muted-foreground">{option.help}</span>
				{/if}
			</span>
		</Label>
	{/each}
</RadioGroup.Root>
