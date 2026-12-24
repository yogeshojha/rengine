<script lang="ts">
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import * as Dialog from '$lib/components/ui/dialog';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import { Input } from '$lib/components/ui/input';
	import FormField from '$lib/components/form-field.svelte';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import Check from '@lucide/svelte/icons/check';
	import { browser } from '$app/environment';
	import { toast } from 'svelte-sonner';

	interface Props {
		currentQuery: string;
		storageKey?: string;
		description?: string;
		placeholder?: string;
		onApply: (query: string) => void;
	}

	let {
		currentQuery,
		onApply,
		storageKey = STORAGE_KEYS.targetViews,
		description,
		placeholder = 'Responding web assets'
	}: Props = $props();

	interface SavedView {
		name: string;
		query: string;
	}

	const key = () => storageKey;

	let views = $state<SavedView[]>(load());
	let saveOpen = $state(false);
	let newName = $state('');
	let pendingDelete = $state<SavedView | null>(null);
	let menuOpen = $state(false);

	let trimmed = $derived(newName.trim());
	let canSave = $derived(trimmed.length > 0);
	let isOverwrite = $derived(canSave && views.some((v) => v.name === trimmed));

	function load(): SavedView[] {
		if (!browser) return [];
		try {
			const values: unknown = JSON.parse(localStorage.getItem(key()) ?? '[]');
			return Array.isArray(values)
				? values.filter((v) => typeof v?.name === 'string' && typeof v.query === 'string')
				: [];
		} catch {
			return [];
		}
	}

	function persist(next: SavedView[]) {
		try {
			localStorage.setItem(key(), JSON.stringify(next));
			views = next;
			return true;
		} catch {
			toast.error('Could not save views in this browser');
			return false;
		}
	}

	function confirmSave(e: Event) {
		e.preventDefault();
		if (!canSave) return;
		const overwrite = isOverwrite;
		if (
			!persist([...views.filter((v) => v.name !== trimmed), { name: trimmed, query: currentQuery }])
		)
			return;
		saveOpen = false;
		toast.success(overwrite ? `View "${trimmed}" updated` : `View "${trimmed}" saved`);
	}

	function confirmDelete() {
		if (!pendingDelete) return;
		const name = pendingDelete.name;
		if (!persist(views.filter((v) => v !== pendingDelete))) return;
		pendingDelete = null;
		toast.success(`View "${name}" deleted`);
	}

	$effect(() => {
		if (!saveOpen) newName = '';
	});
</script>

<DropdownMenu.Root bind:open={menuOpen}>
	<DropdownMenu.Trigger>
		{#snippet child({ props })}
			<Button size="sm" {...props} variant="outline" aria-label="Views">
				<Bookmark class="h-4 w-4" />
				<span class="hidden sm:inline">Views</span>
			</Button>
		{/snippet}
	</DropdownMenu.Trigger>
	<DropdownMenu.Content align="end" class="w-56">
		<DropdownMenu.Item onclick={() => (saveOpen = true)} class="gap-2">
			<Plus class="h-4 w-4" />
			Save current view
		</DropdownMenu.Item>
		{#if views.length > 0}
			<DropdownMenu.Separator />
			<DropdownMenu.Label>Saved</DropdownMenu.Label>
			<ScrollArea class="min-h-0 [&>[data-slot=scroll-area-viewport]]:max-h-[45vh]">
				{#each views as view (view.name)}
					{@const active = view.query === currentQuery}
					<DropdownMenu.Item
						onSelect={() => onApply(view.query)}
						aria-current={active ? 'true' : undefined}
					>
						<Check class={active ? 'opacity-100' : 'opacity-0'} />
						<Hint text={view.name}>
							{#snippet child(props)}
								<span {...props} class="min-w-0 truncate {active ? 'font-medium' : ''}"
									>{view.name}</span
								>
							{/snippet}
						</Hint>
					</DropdownMenu.Item>
				{/each}</ScrollArea
			>
			<DropdownMenu.Separator />
			<DropdownMenu.Sub>
				<DropdownMenu.SubTrigger class="gap-2">
					<Trash2 class="size-4 text-muted-foreground" />
					Delete a view
				</DropdownMenu.SubTrigger>
				<DropdownMenu.SubContent class="w-56"
					><ScrollArea class="[&>[data-slot=scroll-area-viewport]]:max-h-[45vh]">
						{#each views as view (view.name)}
							<DropdownMenu.Item
								variant="destructive"
								onSelect={() => (pendingDelete = view)}
								aria-label="Delete view {view.name}"
							>
								<Hint text={view.name}>
									{#snippet child(props)}
										<span {...props} class="min-w-0 truncate">{view.name}</span>
									{/snippet}
								</Hint>
							</DropdownMenu.Item>
						{/each}
					</ScrollArea></DropdownMenu.SubContent
				>
			</DropdownMenu.Sub>
		{/if}
	</DropdownMenu.Content>
</DropdownMenu.Root>

<ConfirmDialog
	open={!!pendingDelete}
	title="Delete view"
	description={`Saved view "${pendingDelete?.name ?? ''}" is removed.`}
	confirmLabel="Delete"
	destructive
	onOpenChange={(o) => {
		if (!o) pendingDelete = null;
	}}
	onConfirm={confirmDelete}
/>

<Dialog.Root bind:open={saveOpen}>
	<Dialog.Content size="sm" class="gap-0 p-0">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>Save view</Dialog.Title>
			{#if description}<Dialog.Description>{description}</Dialog.Description>{/if}</Dialog.Header
		>
		<form onsubmit={confirmSave}>
			<div class="px-6 py-5">
				<FormField label="View name">
					{#snippet children({ id })}
						<Input {id} bind:value={newName} {placeholder} maxlength={80} autofocus />
					{/snippet}
				</FormField>
			</div>
			<Dialog.Footer class="border-t px-6 py-4">
				<Button type="button" variant="outline" onclick={() => (saveOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={!canSave}>{isOverwrite ? 'Update view' : 'Save'}</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
