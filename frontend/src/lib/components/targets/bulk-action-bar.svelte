<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import Building2 from '@lucide/svelte/icons/building-2';
	import Play from '@lucide/svelte/icons/play';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Tag from '@lucide/svelte/icons/tag';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Button } from '$lib/components/ui/button';
	import SelectionActionBar from '$lib/components/selection-action-bar.svelte';
	import { ENRICHMENT_KINDS, type EnrichmentKind } from '$lib/types/target';

	interface Props {
		selectedCount: number;
		tags: { id: string; name: string; color: string }[];
		organizations: { id: string; name: string }[];
		onScan: () => void;
		onDelete: () => void;
		onClear: () => void;
		onEnrich: (kind: EnrichmentKind) => void;
		onAddTag: (name: string) => void;
		onAddOrg: (name: string) => void;
	}

	let {
		selectedCount,
		tags,
		organizations,
		onScan,
		onDelete,
		onClear,
		onEnrich,
		onAddTag,
		onAddOrg
	}: Props = $props();
</script>

<SelectionActionBar {selectedCount} noun="target" {onClear}>
	{#if may(Feature.SCANS)}
		<Button variant="ghost" size="sm" class="font-medium" onclick={onScan}>
			<Play class="h-3.5 w-3.5 text-muted-foreground" />
			Scan
		</Button>
	{/if}

	{#if may(Feature.TARGETS)}
		<DropdownMenu.Root>
			<DropdownMenu.Trigger>
				{#snippet child({ props })}
					<Button {...props} variant="ghost" size="sm" class="font-medium">
						<RefreshCw class="h-3.5 w-3.5 text-muted-foreground" />
						Enrich
					</Button>
				{/snippet}
			</DropdownMenu.Trigger>
			<DropdownMenu.Content align="center" class="w-52">
				{#each ENRICHMENT_KINDS as e (e.kind)}
					<DropdownMenu.Item onclick={() => onEnrich(e.kind)}>Re-run {e.label}</DropdownMenu.Item>
				{/each}
			</DropdownMenu.Content>
		</DropdownMenu.Root>

		<DropdownMenu.Root>
			<DropdownMenu.Trigger>
				{#snippet child({ props })}
					<Button {...props} variant="ghost" size="sm" class="font-medium">
						<Tag class="h-3.5 w-3.5 text-muted-foreground" />
						Tag
					</Button>
				{/snippet}
			</DropdownMenu.Trigger>
			<DropdownMenu.Content align="center" class="max-h-72 w-48">
				{#if tags.length === 0}
					<DropdownMenu.Item disabled>No tags</DropdownMenu.Item>
				{:else}
					{#each tags as tag (tag.id)}
						<DropdownMenu.Item onclick={() => onAddTag(tag.name)} class="gap-2">
							<span class="h-2.5 w-2.5 shrink-0 rounded-full" style="background-color: {tag.color}"
							></span>
							<span class="truncate">{tag.name}</span>
						</DropdownMenu.Item>
					{/each}
				{/if}
			</DropdownMenu.Content>
		</DropdownMenu.Root>

		<DropdownMenu.Root>
			<DropdownMenu.Trigger>
				{#snippet child({ props })}
					<Button {...props} variant="ghost" size="sm" class="font-medium">
						<Building2 class="h-3.5 w-3.5 text-muted-foreground" />
						Organization
					</Button>
				{/snippet}
			</DropdownMenu.Trigger>
			<DropdownMenu.Content align="center" class="max-h-72 w-48">
				{#if organizations.length === 0}
					<DropdownMenu.Item disabled>No organizations</DropdownMenu.Item>
				{:else}
					{#each organizations as org (org.id)}
						<DropdownMenu.Item onclick={() => onAddOrg(org.name)} class="truncate">
							{org.name}
						</DropdownMenu.Item>
					{/each}
				{/if}
			</DropdownMenu.Content>
		</DropdownMenu.Root>
	{/if}

	{#if may(Feature.DELETE)}
		<Button
			variant="ghost"
			size="sm"
			class="font-medium text-destructive hover:bg-destructive/10 hover:text-destructive"
			onclick={onDelete}
		>
			<Trash2 class="h-3.5 w-3.5" />
			Delete
		</Button>
	{/if}
</SelectionActionBar>
