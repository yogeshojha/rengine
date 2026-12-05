<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import * as Sheet from '$lib/components/ui/sheet';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import * as Table from '$lib/components/ui/table';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { compareApi } from '$lib/api/compare';
	import ChangeBar from '$lib/components/scans/compare/change-bar.svelte';
	import { COMPARABILITY_LABEL } from '$lib/config/compare';
	import { ROUTES } from '$lib/config/routes';
	import { COMPARABILITY, type RunSide, type ScanComparison } from '$lib/types/compare';
	import { formatDateTime } from '$lib/utilities/dates';
	import { SCAN_STATUS_LABEL } from '$lib/utilities/scan-status';
	import { formatSeconds } from '$lib/utilities/format';
	import type { ScanStatus } from '$lib/types/scan';

	interface Props {
		projectId: string;
		current: string | null;
		baseline: string | null;
		onClose: () => void;
	}

	let { projectId, current, baseline, onClose }: Props = $props();

	let data = $state<ScanComparison | null>(null);
	let failed = $state(false);
	let error = $state<string | undefined>(undefined);
	let attempt = $state(0);

	$effect(() => {
		const c = current;
		const b = baseline;
		void attempt;
		if (!c) return;
		let live = true;
		data = null;
		failed = false;
		error = undefined;
		compareApi
			.comparison(projectId, c, b)
			.then((r) => {
				if (live) data = r;
			})
			.catch((e) => {
				if (!live) return;
				failed = true;
				error = e instanceof Error ? e.message : undefined;
			});
		return () => {
			live = false;
		};
	});

	const n = (v: number) => formatCount(v);
	const delta = (a: number, b: number) =>
		b - a > 0 ? `+${n(b - a)}` : b - a < 0 ? `−${n(a - b)}` : '0';
	const side = (r: RunSide) =>
		`${r.engine_name} · ${r.started_at ? formatDateTime(r.started_at) : 'not started'} · ${SCAN_STATUS_LABEL[r.status as ScanStatus]}${r.duration_seconds != null ? ` · ${formatSeconds(r.duration_seconds)}` : ''}`;
</script>

<Sheet.Root open={!!current} onOpenChange={(o) => !o && onClose()}>
	<Sheet.Content side="bottom" class="max-h-[70vh] gap-0 bg-card">
		<Sheet.Header class="border-b pb-3">
			<Sheet.Title class="flex flex-wrap items-center gap-2 text-base">
				Compare scans
				{#if data}
					<span class="font-mono text-sm font-normal text-muted-foreground"
						>{data.target_value}</span
					>
					<span
						class="rounded border px-1.5 py-0.5 text-2xs font-normal {data.comparability ===
						COMPARABILITY.LIKE_FOR_LIKE
							? 'border-border text-muted-foreground'
							: 'border-warning/40 text-warning'}">{COMPARABILITY_LABEL[data.comparability]}</span
					>
				{/if}
			</Sheet.Title>
			<Sheet.Description>{data?.headline ?? ''}</Sheet.Description>
		</Sheet.Header>
		<ScrollArea class="min-h-0 flex-1 [&_[data-slot=scroll-area-viewport]]:max-h-[calc(70vh-9rem)]">
			<div class="px-4 py-3">
				{#if failed}
					<EmptyState
						compact
						icon={TriangleAlert}
						title="Comparison not loaded"
						description={error}
					>
						<Button size="sm" variant="outline" onclick={() => attempt++}>Retry</Button>
					</EmptyState>
				{:else if !data}
					<div class="space-y-2">
						{#each { length: 5 } as _, i (i)}<Skeleton class="h-6 rounded" />{/each}
					</div>
				{:else}
					{@const material = data.run_diff.filter((d) => d.material)}
					{#if material.length}
						<div class="mb-3 rounded-md border border-warning/30 bg-warning/5 px-3 py-2 text-xs">
							{#each material as d (d.key)}
								<div>
									<span class="font-medium">{d.label}:</span>
									{d.baseline ?? 'none'} → {d.current ?? 'none'}
								</div>
							{/each}
						</div>
					{/if}
					<div class="mb-2 grid gap-1 text-xs text-muted-foreground sm:grid-cols-2">
						<div>
							<span class="font-medium text-foreground">Baseline</span> · {side(data.baseline)}
						</div>
						<div>
							<span class="font-medium text-foreground">Current</span> · {side(data.current)}
						</div>
					</div>
					<Table.Root class="min-w-[560px] text-xs">
						<Table.Header>
							<Table.Row>
								<Table.Head>Dimension</Table.Head>
								<Table.Head class="text-right">Baseline</Table.Head>
								<Table.Head class="text-right">Current</Table.Head>
								<Table.Head class="text-right">Delta</Table.Head>
								<Table.Head class="w-40"><span class="sr-only">Change</span></Table.Head>
								<Table.Head>Note</Table.Head>
							</Table.Row>
						</Table.Header>
						<Table.Body>
							{#each data.dimensions as d (d.dimension)}
								<Table.Row>
									<Table.Cell>{d.label}</Table.Cell>
									<Table.Cell class="text-right font-mono text-muted-foreground tabular-nums"
										>{d.verdict.covered_baseline ? n(d.total_baseline) : 'Not scanned'}</Table.Cell
									>
									<Table.Cell class="text-right font-mono tabular-nums"
										>{d.verdict.covered_current ? n(d.total_current) : 'Not scanned'}</Table.Cell
									>
									<Table.Cell class="text-right font-mono font-semibold tabular-nums"
										>{d.verdict.covered_baseline && d.verdict.covered_current
											? delta(d.total_baseline, d.total_current)
											: ''}</Table.Cell
									>
									<Table.Cell><ChangeBar delta={d} /></Table.Cell>
									<Table.Cell class="text-2xs whitespace-normal text-muted-foreground">
										{d.verdict.comparability === COMPARABILITY.LIKE_FOR_LIKE ? '' : d.verdict.note}
									</Table.Cell>
								</Table.Row>
							{/each}
						</Table.Body>
					</Table.Root>
				{/if}
			</div>
		</ScrollArea>
		{#if data}
			<Sheet.Footer class="flex-row justify-end border-t py-3">
				<Button
					size="sm"
					class="gap-1.5"
					href={ROUTES.compare(data.current.scan_id, data.baseline.scan_id)}
				>
					Open comparison <ExternalLink class="size-3.5" />
				</Button>
			</Sheet.Footer>
		{/if}
	</Sheet.Content>
</Sheet.Root>
