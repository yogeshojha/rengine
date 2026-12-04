<script lang="ts">
	import { untrack } from 'svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import ArrowUpRightIcon from '@lucide/svelte/icons/arrow-up-right';
	import BellOffIcon from '@lucide/svelte/icons/bell-off';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import { toast } from 'svelte-sonner';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import { bountyProgramsApi } from '$lib/api/bounty-programs';
	import {
		EVENT_PAGE_SIZE,
		EVENT_TONE,
		EVENT_TONE_BG,
		assetIcon
	} from '$lib/config/bounty-programs';
	import { auth } from '$lib/stores/auth.svelte';
	import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
	import { relativeTime } from '$lib/utilities/dates';
	import { BountyEventKind, EventTone, type BountyEvent } from '$lib/types/bounty-program';

	interface Props {
		onOpenProgram: (handle: string, platform: string) => void;
	}

	let { onOpenProgram }: Props = $props();

	let events = $state<BountyEvent[]>([]);
	let total = $state(0);
	let pageIndex = $state(0);
	let loading = $state(true);
	let failed = $state<string | null>(null);
	let filter = $state('all');

	const TAB_KINDS = [
		BountyEventKind.ScopeAdded,
		BountyEventKind.ProgramAdded,
		BountyEventKind.WentOutOfScope
	];
	let tabs = $derived([
		{ key: 'all', label: 'Everything' },
		...TAB_KINDS.map((kind) => ({ key: kind, label: bountyVocabulary.eventLabel(kind) }))
	]);

	$effect(() => {
		untrack(() => void bountyVocabulary.load());
	});

	let seq = 0;

	async function load(kind: string, index: number) {
		const mine = ++seq;
		loading = true;
		try {
			const result = await bountyProgramsApi.events(
				index + 1,
				EVENT_PAGE_SIZE,
				kind === 'all' ? null : kind
			);
			if (mine !== seq) return;
			events = result.items;
			total = result.total;
			failed = null;
		} catch (error) {
			if (mine !== seq) return;
			failed = error instanceof Error ? error.message : 'Updates not loaded';
			toast.error(failed);
			events = [];
			total = 0;
		} finally {
			if (mine === seq) loading = false;
		}
	}

	$effect(() => {
		void load(filter, pageIndex);
	});

	// mark seen on an administrator's read
	$effect(() => {
		if (!auth.user?.is_superuser || loading || events.length === 0) return;
		void bountyProgramsApi.markEventsSeen().catch(() => {});
	});

	function onFilter(key: string) {
		filter = key;
		pageIndex = 0;
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<div class="border-b px-2">
		<CountTabs {tabs} value={filter} onChange={onFilter} />
	</div>

	{#if loading}
		<RowSkeleton rows={6} avatar="size-7 rounded-md" trailing="h-3.5 w-20" />
	{:else if failed}
		<EmptyState
			icon={TriangleAlertIcon}
			title="Updates not loaded"
			description={failed}
			compact
			class="rounded-none border-0 bg-transparent py-16"
		>
			<Button variant="outline" size="sm" onclick={() => load(filter, pageIndex)}>Retry</Button>
		</EmptyState>
	{:else if events.length === 0}
		<EmptyState
			icon={BellOffIcon}
			title="No changes"
			compact
			class="rounded-none border-0 bg-transparent py-16"
		/>
	{:else}
		{#each events as event (event.id)}
			{@const Icon = assetIcon(event.icon)}
			<div class="flex items-start gap-3 border-b px-4 py-3 last:border-b-0">
				<span
					aria-hidden="true"
					class="flex size-7 shrink-0 items-center justify-center rounded-md {EVENT_TONE_BG[
						event.tone
					] ?? 'bg-muted'}"
				>
					<Icon class="size-3.5 {EVENT_TONE[event.tone] ?? 'text-muted-foreground'}" />
				</span>

				<div class="flex min-w-0 flex-1 flex-col gap-0.5">
					<div class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
						<span class="text-sm font-medium">{event.label}</span>
						<button
							type="button"
							onclick={() => onOpenProgram(event.handle, event.platform)}
							class="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
						>
							{event.program_name}
							<ArrowUpRightIcon class="size-3" />
						</button>
						{#if event.actionable && event.tone !== EventTone.Muted}
							<Badge variant={event.tone === EventTone.Warning ? 'warning' : 'info'}>
								{event.tone === EventTone.Warning ? 'Action needed' : 'Review'}
							</Badge>
						{/if}
					</div>

					{#if event.asset_identifier}
						<span class="font-mono text-xs break-all text-muted-foreground">
							{event.asset_identifier}
						</span>
					{/if}
					{#if event.detail}
						<span class="text-xs text-muted-foreground">{event.detail}</span>
					{/if}
				</div>

				<span class="shrink-0 text-xs whitespace-nowrap text-muted-foreground">
					{relativeTime(event.created_at)}
				</span>
			</div>
		{/each}
	{/if}

	{#if total > EVENT_PAGE_SIZE}
		<ResultsPagination
			page={pageIndex}
			pageSize={EVENT_PAGE_SIZE}
			{total}
			noun="update"
			onPage={(p) => (pageIndex = p)}
		/>
	{/if}
</Card.Root>
