<script lang="ts">
	import { untrack } from 'svelte';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import MultiSelectCombobox from '$lib/components/multi-select-combobox.svelte';
	import { vulnTemplatesApi } from '$lib/api/vulnerabilities';
	import { auth } from '$lib/stores/auth.svelte';
	import { ROUTES } from '$lib/config/routes';
	import { TemplateOrigin } from '$lib/config/vulnerabilities';
	import { emptyTemplateFilter } from '$lib/types/vuln-template';
	import type { VulnTemplateRead } from '$lib/types/vuln-template';

	interface Props {
		id: string;
		value: string[];
		onChange: (value: string[]) => void;
	}

	let { id, value, onChange }: Props = $props();

	let templates = $state<VulnTemplateRead[]>([]);
	let loaded = $state(false);
	let failed = $state(false);

	const isAdmin = $derived(auth.user?.is_superuser ?? false);

	$effect(() => {
		untrack(() => {
			vulnTemplatesApi
				.search({ ...emptyTemplateFilter(), origins: [TemplateOrigin.CUSTOM], limit: 200 })
				.then((res) => {
					templates = res.items;
					failed = false;
				})
				.catch(() => {
					templates = [];
					failed = true;
				})
				.finally(() => (loaded = true));
		});
	});

	let items = $derived(templates.map((t) => ({ id: t.id, label: t.name })));
	let selected = $derived(
		value.map((id) => ({ id, label: templates.find((t) => t.id === id)?.name ?? id }))
	);
</script>

{#if loaded && failed}
	<p class="w-[280px] max-w-full text-right text-2xs text-destructive">
		Custom templates not loaded.
	</p>
{:else if loaded && templates.length === 0}
	<div class="w-[280px] max-w-full text-right">
		<p class="text-2xs text-muted-foreground">No custom templates.</p>
		{#if isAdmin}
			<Button
				variant="link"
				size="sm"
				class="hit-24 h-auto px-0 text-2xs"
				href={ROUTES.arsenal('nuclei')}
			>
				Upload in Arsenal
			</Button>
		{/if}
	</div>
{:else}
	<div class="w-[280px] max-w-full space-y-1">
		<MultiSelectCombobox
			{id}
			{items}
			{selected}
			onSelect={(item) => onChange(value.includes(item.id) ? value : [...value, item.id])}
			onRemove={(item) => onChange(value.filter((v) => v !== item.id))}
			allowCreate={false}
			placeholder="Search templates…"
			emptyText="No matching custom templates."
		/>
		{#if value.length}
			<Badge variant="secondary" class="text-2xs font-normal">
				{value.length} selected
			</Badge>
		{/if}
	</div>
{/if}
