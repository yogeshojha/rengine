<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as Field from '$lib/components/ui/field';

	interface Props {
		label: string;
		description?: string;
		error?: string;
		required?: boolean;
		class?: string;
		children: Snippet<[{ id: string; labelId: string }]>;
	}

	let { label, description, error, required = false, class: className, children }: Props = $props();

	const fieldId = $props.id();
	const labelId = `${fieldId}-label`;
</script>

<Field.Field class={className} data-invalid={error ? true : undefined}>
	<Field.Label id={labelId} for={fieldId}>
		<span>
			{label}{#if required}<span class="ms-0.5 text-destructive" aria-hidden="true">*</span>{/if}
		</span>
	</Field.Label>
	{@render children({ id: fieldId, labelId })}
	{#if error}
		<Field.Error>{error}</Field.Error>
	{:else if description}
		<Field.Description>{description}</Field.Description>
	{/if}
</Field.Field>
