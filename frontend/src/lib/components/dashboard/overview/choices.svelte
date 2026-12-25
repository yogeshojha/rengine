<script lang="ts" generics="T extends string">
	import * as ToggleGroup from '$lib/components/ui/toggle-group';

	let {
		label,
		value,
		items,
		onSelect,
		wrap = false
	}: {
		label: string;
		value: T;
		items: readonly { id: T; label: string }[];
		onSelect: (id: T) => void;
		wrap?: boolean;
	} = $props();
</script>

<ToggleGroup.Root
	type="single"
	size="sm"
	spacing={1}
	aria-label={label}
	class={['toggle', wrap && 'wrap']}
	{value}
	onValueChange={(next) => {
		const item = items.find((i) => i.id === next);
		if (item) onSelect(item.id);
	}}
>
	{#each items as item (item.id)}
		<ToggleGroup.Item value={item.id} class="h-auto min-w-0">{item.label}</ToggleGroup.Item>
	{/each}
</ToggleGroup.Root>
