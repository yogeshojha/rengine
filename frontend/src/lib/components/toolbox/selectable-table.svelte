<script lang="ts">
	import { untrack } from 'svelte';
	import { SvelteMap, SvelteSet } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import * as Table from '$lib/components/ui/table';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import * as InputGroup from '$lib/components/ui/input-group';
	import { Button } from '$lib/components/ui/button';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import Hint from '$lib/components/hint.svelte';
	import SelectionActionBar from '$lib/components/selection-action-bar.svelte';
	import ResultCell from './result-cell.svelte';
	import Search from '@lucide/svelte/icons/search';
	import Copy from '@lucide/svelte/icons/copy';
	import Plus from '@lucide/svelte/icons/plus';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import { targetsApi } from '$lib/api/targets';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { targetsStore } from '$lib/stores/targets.svelte';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { ROUTES } from '$lib/config/routes';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { ADD_TARGETS_BATCH, SELECT_FILTER_AT, SELECT_ROW_PAGE } from '$lib/config/toolbox';
	import type { Cell, ResultBlock } from '$lib/types/toolbox';

	interface Props {
		block: ResultBlock;
		organization?: string | null;
		onLookup?: (value: string, tool: string | null) => void;
		onNavigate?: () => void;
	}

	let { block, organization = null, onLookup, onNavigate }: Props = $props();

	interface Entry {
		cells: Cell[];
		key: string | null;
		text: string;
	}

	const picked = new SvelteSet<string>();
	const added = new SvelteMap<string, { id: string | null; existed: boolean }>();
	let query = $state('');
	let limit = $state(SELECT_ROW_PAGE);
	let group = $state(true);
	let adding = $state(false);

	const project = $derived(projectsStore.activeProject);
	const adds = $derived(may(Feature.TARGETS));
	const entries = $derived<Entry[]>(
		block.rows.map((cells, i) => ({
			cells,
			key: block.keys[i] ?? null,
			text: cells
				.map((c) => c.value)
				.join(' ')
				.toLowerCase()
		}))
	);
	const needle = $derived(query.trim().toLowerCase());
	const filtered = $derived(needle ? entries.filter((e) => e.text.includes(needle)) : entries);
	const visible = $derived(filtered.slice(0, limit));
	const remaining = $derived(filtered.length - visible.length);
	const open = (e: Entry) => e.key !== null && !added.has(e.key);
	const pickable = $derived(filtered.filter(open).map((e) => e.key as string));
	const allPicked = $derived(pickable.length > 0 && pickable.every((k) => picked.has(k)));
	const somePicked = $derived(!allPicked && pickable.some((k) => picked.has(k)));
	const noun = (n: number) => (n === 1 ? 'target' : 'targets');

	$effect(() => {
		void needle;
		limit = SELECT_ROW_PAGE;
	});

	$effect(() => {
		void block;
		untrack(() => {
			picked.clear();
			added.clear();
			query = '';
		});
	});

	function tracked(done: { id: string | null; existed: boolean }): Cell {
		return {
			value: 'Target',
			tone: 'success',
			note: done.existed ? null : 'added',
			href: done.id ? ROUTES.target(done.id) : null,
			mono: false,
			identity: null,
			lookup: null
		};
	}

	function toggle(key: string, on: boolean) {
		if (on) picked.add(key);
		else picked.delete(key);
	}

	function toggleAll() {
		if (allPicked) for (const k of pickable) picked.delete(k);
		else for (const k of pickable) picked.add(k);
	}

	async function copy() {
		const ok = await writeClipboard([...picked].join('\n'));
		if (ok) toast.success(`${picked.size} copied`);
		else toast.error('Not copied. The browser blocked clipboard access.');
	}

	async function add() {
		if (!project) {
			toast.error('No project selected. Select a project, then add targets.');
			return;
		}
		const values = [...picked];
		const organizations = group && organization ? [organization] : [];
		let imported = 0;
		let existing = 0;
		const failures: string[] = [];
		let stopped: string | null = null;
		adding = true;
		for (let i = 0; i < values.length; i += ADD_TARGETS_BATCH) {
			try {
				const response = await targetsApi.bulkCreate({
					project_slug: project.slug,
					targets: values.slice(i, i + ADD_TARGETS_BATCH),
					organization_names: organizations
				});
				imported += response.imported;
				existing += response.skipped_duplicates;
				for (const result of response.results) {
					if (result.success || result.duplicate) {
						added.set(result.target_value, {
							id: result.target_id,
							existed: result.duplicate
						});
					} else failures.push(`${result.target_value}: ${result.error ?? 'not added'}`);
				}
			} catch (e) {
				stopped = e instanceof Error ? e.message : 'The API did not respond.';
				break;
			}
		}
		adding = false;
		for (const key of added.keys()) picked.delete(key);
		if (imported) void targetsStore.refresh();
		if (stopped) {
			toast.error(
				imported ? `${imported} of ${values.length} targets added` : 'Targets not added',
				{ description: stopped }
			);
			return;
		}
		if (imported) {
			toast.success(`${imported} ${noun(imported)} added`, {
				description: existing ? `${existing} already in this project` : undefined
			});
		} else if (existing) {
			toast.info(`${existing} already in this project`);
		}
		if (failures.length) {
			toast.warning(`${failures.length} not added`, {
				description: failures.slice(0, 3).join('\n')
			});
		}
	}
</script>

<div class="space-y-2">
	{#if block.rows.length > SELECT_FILTER_AT}
		<div class="flex items-center gap-2">
			<InputGroup.Root class="h-8 max-w-xs flex-1">
				<InputGroup.Addon><Search class="size-4" /></InputGroup.Addon>
				<InputGroup.Input bind:value={query} placeholder="Filter" aria-label="Filter rows" />
			</InputGroup.Root>
			{#if needle}
				<span class="text-2xs text-muted-foreground tabular-nums">
					{filtered.length} of {entries.length}
				</span>
			{/if}
		</div>
	{/if}

	<Table.Root>
		<Table.Header>
			<Table.Row>
				<Table.Head class="w-6 pl-3">
					<Checkbox
						checked={allPicked}
						indeterminate={somePicked}
						disabled={pickable.length === 0}
						onCheckedChange={toggleAll}
						aria-label="Select all rows"
					/>
				</Table.Head>
				{#each block.columns as column (column)}
					<Table.Head>{column}</Table.Head>
				{/each}
			</Table.Row>
		</Table.Header>
		<Table.Body>
			{#each visible as entry, i (entry.key ?? `row:${i}`)}
				{@const done = entry.key !== null ? added.get(entry.key) : undefined}
				<Table.Row data-state={entry.key && picked.has(entry.key) ? 'selected' : undefined}>
					<Table.Cell class="pl-3 align-top">
						<span class="flex h-5 items-center">
							{#if done}
								<CircleCheck
									class="size-4 {done.existed ? 'text-muted-foreground' : 'text-success'}"
									aria-label={done.existed ? 'Already a target' : 'Added as a target'}
								/>
							{:else if entry.key !== null}
								<Checkbox
									checked={picked.has(entry.key)}
									onCheckedChange={(on) => toggle(entry.key as string, on === true)}
									aria-label="Select {entry.key}"
								/>
							{/if}
						</span>
					</Table.Cell>
					{#each entry.cells as cell, j (j)}
						<Table.Cell class="align-top whitespace-normal">
							<ResultCell
								cell={done && j === entry.cells.length - 1 ? tracked(done) : cell}
								{onLookup}
								{onNavigate}
							/>
						</Table.Cell>
					{/each}
				</Table.Row>
			{/each}
		</Table.Body>
	</Table.Root>

	{#if filtered.length === 0}
		<p class="text-sm text-muted-foreground">No rows match the filter.</p>
	{:else if remaining > 0}
		<div class="flex items-center gap-3 border-t border-border/60 px-2 pt-1.5 text-xs">
			<button
				type="button"
				onclick={() => (limit += SELECT_ROW_PAGE)}
				class="text-muted-foreground hover:text-foreground"
			>
				Show {Math.min(SELECT_ROW_PAGE, remaining)} more
			</button>
			<button
				type="button"
				onclick={() => (limit = filtered.length)}
				class="text-muted-foreground hover:text-foreground"
			>
				Show all {filtered.length}
			</button>
		</div>
	{/if}

	{#if picked.size > 0}
		<SelectionActionBar
			sticky
			selectedCount={picked.size}
			noun="row"
			onClear={() => picked.clear()}
		>
			<Button variant="ghost" size="sm" onclick={copy}>
				<Copy class="size-3.5" />
				Copy
			</Button>
			{#if organization && adds}
				<label class="flex cursor-pointer items-center gap-1.5 px-2 text-xs">
					<Checkbox bind:checked={group} aria-label="Group under {organization}" />
					Group under <span class="max-w-40 truncate font-medium">{organization}</span>
				</label>
			{/if}
			{#if adds}
				{#if project}
					<LoadingButton size="sm" loading={adding} loadingLabel="Adding" onclick={add}>
						<Plus class="size-3.5" />
						Add {picked.size}
						{noun(picked.size)}
					</LoadingButton>
				{:else}
					<Hint text="No project selected">
						{#snippet child(props)}
							<span {...props} class="inline-flex">
								<Button size="sm" disabled>
									<Plus class="size-3.5" />
									Add {picked.size}
									{noun(picked.size)}
								</Button>
							</span>
						{/snippet}
					</Hint>
				{/if}
			{/if}
		</SelectionActionBar>
	{/if}
</div>
