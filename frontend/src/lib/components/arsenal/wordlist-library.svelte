<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Upload from '@lucide/svelte/icons/upload';
	import * as Card from '$lib/components/ui/card';
	import * as Select from '$lib/components/ui/select';
	import { Button } from '$lib/components/ui/button';
	import { Label } from '$lib/components/ui/label';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import Hint from '$lib/components/hint.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import SelectionDeleteBar from '$lib/components/selection-delete-bar.svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import WordlistSheet from './wordlist-sheet.svelte';
	import WordlistRow from './wordlist-row.svelte';
	import { WORDLIST_COLUMNS, WORDLIST_LEAD_COLUMNS } from './columns';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import {
		fitColumns,
		selectAllState,
		trackWidth
	} from '$lib/components/scans/results/table/columns';
	import { wordlists as store } from '$lib/stores/wordlists.svelte';
	import { wordlistsApi } from '$lib/api/wordlists';
	import { auth } from '$lib/stores/auth.svelte';
	import { relativeTime } from '$lib/utilities/dates';
	import {
		MAX_WORDLIST_UPLOAD,
		WORDLIST_KINDS,
		WORDLIST_KIND_LABELS,
		WordlistOrigin,
		type Wordlist,
		type WordlistKind
	} from '$lib/types/wordlist';

	const ALL = 'all';

	const isAdmin = $derived(auth.user?.is_superuser ?? false);

	let kindFilter = $state<string>(ALL);
	let uploadKind = $state<WordlistKind>(WORDLIST_KINDS[0]);
	let uploading = $state(false);
	let fileInput = $state<HTMLInputElement | null>(null);
	let removing = $state<Wordlist | null>(null);
	let deleting = $state(false);
	let viewing = $state<Wordlist | null>(null);
	let attempted = $state(false);
	const picked = new SvelteSet<string>();

	$effect(() => {
		untrack(() => store.fetch().finally(() => (attempted = true)));
	});

	let failed = $derived(attempted && !store.hasFetched && !store.isLoading);

	let items = $derived(
		kindFilter === ALL ? store.wordlists : store.wordlists.filter((w) => w.kind === kindFilter)
	);
	let counts = $derived(
		Object.fromEntries(
			WORDLIST_KINDS.map((k) => [k, store.wordlists.filter((w) => w.kind === k).length])
		) as Record<WordlistKind, number>
	);

	function toggleCheck(id: string) {
		if (picked.has(id)) picked.delete(id);
		else picked.add(id);
	}

	let tableWidth = $state(0);
	const customIds = $derived(
		items.filter((w) => w.origin !== WordlistOrigin.BUILTIN).map((w) => w.id)
	);
	const selectable = $derived(isAdmin && customIds.length > 0);
	const columns = $derived(
		fitColumns(WORDLIST_COLUMNS, tableWidth, WORDLIST_LEAD_COLUMNS, selectable)
	);
	const selectAll = $derived(
		selectAllState(customIds.filter((id) => picked.has(id)).length, customIds.length)
	);

	function toggleAll() {
		const all = customIds.every((id) => picked.has(id));
		for (const id of customIds) {
			if (all) picked.delete(id);
			else picked.add(id);
		}
	}

	async function upload(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const chosen = Array.from(input.files ?? []);
		input.value = '';
		if (!chosen.length) return;
		if (chosen.length > MAX_WORDLIST_UPLOAD) {
			toast.error(
				`${chosen.length} files selected. The limit is ${MAX_WORDLIST_UPLOAD} per upload.`
			);
			return;
		}
		uploading = true;
		try {
			const files = await Promise.all(
				chosen.map(async (file) => ({
					filename: file.name,
					content: await file.text(),
					name: file.name.replace(/\.[^.]+$/, '')
				}))
			);
			const result = await store.upload({ kind: uploadKind, files });
			if (!result) return;
			if (result.stored.length) {
				const words = result.stored.reduce((sum, w) => sum + w.words, 0);
				toast.success(
					`${result.stored.length} ${result.stored.length === 1 ? 'wordlist' : 'wordlists'} added`,
					{ description: `${formatCount(words)} words` }
				);
			}
			for (const rejection of result.rejected) {
				toast.error(`${rejection.filename} not added`, { description: rejection.reason });
			}
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Wordlists not uploaded');
		} finally {
			uploading = false;
		}
	}

	async function remove() {
		const target = removing;
		if (!target) return;
		deleting = true;
		try {
			if (await store.remove(target.id)) {
				picked.delete(target.id);
				toast.success(`${target.name} deleted`);
				removing = null;
			}
		} finally {
			deleting = false;
		}
	}

	let lastChanged = $derived(
		store.wordlists
			.map((w) => w.updated_at)
			.sort()
			.at(-1) ?? null
	);
</script>

<div class="space-y-6">
	<Card.Root class="gap-0 overflow-hidden py-0" {@attach trackWidth((w) => (tableWidth = w))}>
		<Card.Header class="border-b px-4 py-5">
			<Card.Title>Wordlists</Card.Title>
			{#if lastChanged}
				<Card.Description>Updated {relativeTime(lastChanged)}</Card.Description>
			{/if}
			<Card.Action class="flex flex-wrap items-center justify-end gap-2">
				<Label for="wordlist-upload-kind" class="text-xs font-normal text-muted-foreground">
					Upload as
				</Label>
				<Select.Root type="single" bind:value={uploadKind} disabled={!isAdmin}>
					<Select.Trigger id="wordlist-upload-kind" size="sm" class="w-[190px]">
						{WORDLIST_KIND_LABELS[uploadKind]}
					</Select.Trigger>
					<Select.Content>
						{#each WORDLIST_KINDS as kind (kind)}
							<Select.Item value={kind}>{WORDLIST_KIND_LABELS[kind]}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
				<input
					bind:this={fileInput}
					type="file"
					accept=".txt,.lst,.list,text/plain"
					multiple
					class="hidden"
					onchange={upload}
				/>
				<Hint text={isAdmin ? null : 'Editable by administrators'}>
					{#snippet child(props)}
						<span {...props} class="inline-flex">
							<LoadingButton
								size="sm"
								loading={uploading}
								loadingLabel="Uploading"
								disabled={!isAdmin}
								onclick={() => fileInput?.click()}
							>
								<Upload class="size-4" /> Upload wordlists
							</LoadingButton>
						</span>
					{/snippet}
				</Hint>
			</Card.Action>
		</Card.Header>

		<Card.Content class="p-0">
			<div class="border-b px-1">
				<CountTabs
					tabs={[
						{ key: ALL, label: 'All' },
						...WORDLIST_KINDS.map((kind) => ({ key: kind, label: WORDLIST_KIND_LABELS[kind] }))
					]}
					counts={store.hasFetched ? { [ALL]: store.wordlists.length, ...counts } : null}
					value={kindFilter}
					onChange={(key) => (kindFilter = key)}
				/>
			</div>

			{#if failed}
				<EmptyState
					bare
					icon={TriangleAlert}
					title="Wordlists not loaded"
					description={store.error ?? undefined}
				>
					<Button variant="outline" size="sm" onclick={() => store.fetch()}>Retry</Button>
				</EmptyState>
			{:else if !store.hasFetched}
				<RowSkeleton rows={4} avatar={null} trailing="h-8 w-24 rounded-md" />
			{:else if !items.length}
				<EmptyState
					bare
					icon={Upload}
					title="No wordlists"
					description="Plain text, one word per line."
				/>
			{:else}
				<ScrollArea orientation="horizontal">
					<div role="table" aria-label="Wordlists">
						<ListHeader
							lead={WORDLIST_LEAD_COLUMNS}
							{columns}
							sortKey=""
							sortDir={1}
							onSort={() => {}}
							selectAllChecked={selectAll}
							selectAllLabel="Select every custom wordlist"
							onSelectAll={selectable ? toggleAll : undefined}
						/>
						{#each items as item (item.id)}
							<WordlistRow
								{item}
								{columns}
								{selectable}
								checked={picked.has(item.id)}
								active={viewing?.id === item.id}
								editable={isAdmin}
								onCheck={() => toggleCheck(item.id)}
								onOpen={() => (viewing = item)}
								onRemove={() => (removing = item)}
							/>
						{/each}
					</div>
				</ScrollArea>
			{/if}
		</Card.Content>
	</Card.Root>
</div>

<SelectionDeleteBar
	ids={[...picked]}
	noun="wordlist"
	removes="files"
	remove={(id) => wordlistsApi.remove(id)}
	onDone={async () => {
		picked.clear();
		await store.fetch(true);
		if (store.error) toast.error('Wordlists not refreshed');
	}}
	onClear={() => picked.clear()}
/>

<WordlistSheet
	wordlist={viewing}
	onOpenChange={(open) => {
		if (!open) viewing = null;
	}}
/>

<ConfirmDialog
	destructive
	open={!!removing}
	onOpenChange={(value) => {
		if (!value) removing = null;
	}}
	title="Delete wordlist"
	description={`Wordlist ${removing?.name ?? ''} and its file are removed.`}
	confirmLabel="Delete"
	loadingLabel="Deleting"
	loading={deleting}
	onConfirm={remove}
/>
