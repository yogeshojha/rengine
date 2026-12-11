<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import GitCompareArrows from '@lucide/svelte/icons/git-compare-arrows';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import PanelHead from '$lib/components/panel-head.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { ROUTES, routeLabels } from '$lib/config/routes';
	import { formatSeconds } from '$lib/utilities/format';
	import { formatDateTime } from '$lib/utilities/dates';
	import { runRows, type ComparableRun } from '$lib/types/compare';

	interface Props {
		reason: string;
		currentId: string;
		runs: ComparableRun[];
		loading: boolean;
	}

	let { reason, currentId, runs, loading }: Props = $props();

	let usable = $derived(runs.filter((r) => r.comparable));
	let blocked = $derived(runs.filter((r) => !r.comparable));
</script>

{#if !currentId}
	<EmptyState icon={GitCompareArrows} title="No runs selected">
		<Button variant="outline" size="sm" href={ROUTES.scans}>
			<ArrowLeft class="size-3.5" />
			{routeLabels.scans}
		</Button>
	</EmptyState>
{:else}
	<div class="flex flex-col gap-4">
		<div class="flex gap-3 rounded-lg border border-warning/40 bg-warning/5 p-4">
			<span class="flex h-5 shrink-0 items-center">
				<TriangleAlert class="size-4 text-warning" />
			</span>
			<div class="flex min-w-0 flex-col gap-1">
				<p class="text-sm font-semibold">These two runs cannot be compared</p>
				<p class="text-sm text-muted-foreground">{reason}</p>
			</div>
		</div>

		<div class="overflow-hidden rounded-lg border">
			<PanelHead title="Runs of this target" />
			<ScrollArea class="[&_[data-slot=scroll-area-viewport]]:max-h-[26rem]">
				<div class="flex flex-col">
					{#if loading}
						{#each [0, 1, 2] as i (i)}
							<Skeleton class="m-2 h-12" />
						{/each}
					{:else if !usable.length && !blocked.length}
						<p class="px-5 py-6 text-sm text-muted-foreground">No other finished runs.</p>
					{/if}

					{#each usable as run (run.scan_id)}
						<a
							href={ROUTES.compare(currentId, run.scan_id)}
							class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-5 py-3 transition-colors last:border-b-0 hover:bg-accent/40"
						>
							<GitCompareArrows class="size-3.5 shrink-0 text-muted-foreground" />
							<span class="text-sm font-medium tabular-nums">
								{run.started_at ? formatDateTime(run.started_at) : 'Not started'}
							</span>
							<span class="text-xs text-muted-foreground tabular-nums">
								{[
									run.engine_name,
									run.duration_seconds != null ? formatSeconds(run.duration_seconds) : ''
								]
									.filter(Boolean)
									.join(' · ')}
							</span>
							<span class="ml-auto text-xs text-muted-foreground tabular-nums">
								{formatCount(runRows(run.counts))} rows
							</span>
						</a>
					{/each}

					{#each blocked as run (run.scan_id)}
						<div
							class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-5 py-3 opacity-60 last:border-b-0"
						>
							<span class="text-sm font-medium tabular-nums">
								{run.started_at ? formatDateTime(run.started_at) : 'Not started'}
							</span>
							<span class="text-xs text-muted-foreground">{run.engine_name}</span>
							<span class="w-full text-xs text-muted-foreground">{run.reason}</span>
						</div>
					{/each}
				</div>
			</ScrollArea>
		</div>

		<div class="flex flex-wrap gap-2">
			<Button variant="outline" size="sm" href={ROUTES.scan(currentId)}>
				Open run <ArrowUpRight class="size-3.5" />
			</Button>
			<Button variant="ghost" size="sm" href={ROUTES.scans}>All scans</Button>
		</div>
	</div>
{/if}
