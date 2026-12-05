<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import Search from '@lucide/svelte/icons/search';
	import Layers from '@lucide/svelte/icons/layers';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Sheet from '$lib/components/ui/sheet';
	import * as InputGroup from '$lib/components/ui/input-group';
	import { Button } from '$lib/components/ui/button';
	import CellSkeleton from '$lib/components/skeleton/cell-skeleton.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import EmptyState from '$lib/components/empty-state.svelte';
	import RankedList from './ranked-list.svelte';
	import type { RankedRow } from './ranked-list.svelte';
	import TechIcon from '../tech-icon.svelte';
	import { subdomainsApi } from '$lib/api/subdomains';
	import { SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import type { Facet } from '$lib/utilities/scan-insights';

	interface Props {
		open: boolean;
		total: number;
		hosts: number;
		scanId: string;
		projectId: string;
		onPick: (name: string) => void;
	}

	let { open = $bindable(false), total, hosts, scanId, projectId, onPick }: Props = $props();

	const LIST_LIMIT = 200;

	let query = $state('');
	let items = $state<Facet[]>([]);
	let loading = $state(false);
	let errored = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	let seq = 0;

	function fetchList(q: string) {
		const my = ++seq;
		loading = true;
		errored = false;
		subdomainsApi
			.tech(projectId, scanId, q, LIST_LIMIT)
			.then((r) => {
				if (my === seq) items = r;
			})
			.catch(() => {
				if (my === seq) errored = true;
			})
			.finally(() => {
				if (my === seq) loading = false;
			});
	}

	$effect(() => {
		if (!open) return;
		const q = query;
		clearTimeout(timer);
		timer = setTimeout(() => fetchList(q), q ? SEARCH_DEBOUNCE_MS : 0);
		return () => clearTimeout(timer);
	});

	let rows = $derived<RankedRow[]>(
		items.map((t) => ({ key: t.value, label: t.label, count: t.count, filter: t.value }))
	);

	function pick(name: string) {
		open = false;
		onPick(name);
	}
</script>

<Sheet.Root bind:open>
	<Sheet.Content size="sm" side="right" class="flex flex-col gap-0 p-0">
		<Sheet.Header class="border-b px-5 py-4">
			<Sheet.Title class="flex items-center gap-2">
				<Layers class="size-4 text-muted-foreground" />
				Technology stack
			</Sheet.Title>
			<Sheet.Description>
				{formatCount(total)} technologies across {formatCount(hosts)} web assets.
			</Sheet.Description>
		</Sheet.Header>
		<div class="border-b px-5 py-3">
			<InputGroup.Root>
				<InputGroup.Addon><Search class="size-4" /></InputGroup.Addon>
				<InputGroup.Input
					placeholder="Search technologies…"
					bind:value={query}
					aria-label="Search technologies"
				/>
			</InputGroup.Root>
		</div>
		<ScrollArea class="min-h-0 flex-1">
			<div class="px-5 py-4">
				{#if loading && !items.length}
					<CellSkeleton shape="ranked" rows={8} />
				{:else if errored}
					<EmptyState compact icon={TriangleAlert} title="Technologies not loaded">
						<Button variant="outline" size="sm" onclick={() => fetchList(query)}>Retry</Button>
					</EmptyState>
				{:else if !items.length}
					<EmptyState compact title="No technologies match" />
				{:else}
					<RankedList {rows} base={hosts} onSelect={pick}>
						{#snippet icon(r)}
							<TechIcon name={r.label} class="size-4" />
						{/snippet}
					</RankedList>
					{#if items.length >= LIST_LIMIT}
						<p class="pt-3 text-xs text-muted-foreground">
							First {LIST_LIMIT} shown.
						</p>
					{/if}
				{/if}
			</div>
		</ScrollArea>
	</Sheet.Content>
</Sheet.Root>
