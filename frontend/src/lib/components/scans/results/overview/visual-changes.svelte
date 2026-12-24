<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import VisualCompareDialog from '$lib/components/whats-new/visual-compare-dialog.svelte';
	import ScreenshotThumb from '../screenshot-thumb.svelte';
	import { whatsNewApi } from '$lib/api/whats-new';
	import { viewerZone } from '$lib/utilities/dates';
	import type { ScanRead } from '$lib/types/scan';
	import type { VisualPair } from '$lib/types/whats-new';
	import { exactToken } from '$lib/utilities/scan-insights';

	let {
		scan,
		projectId,
		onFilter
	}: { scan: ScanRead; projectId: string; onFilter: (q: string) => void } = $props();
	let pairs = $state.raw<VisualPair[]>([]);
	let truncated = $state(false);
	let index = $state(0);
	let open = $state(false);

	$effect(() => {
		let stale = false;
		const day = new Intl.DateTimeFormat('sv-SE', { timeZone: viewerZone() }).format(
			new Date(scan.started_at ?? scan.created_at)
		);
		void whatsNewApi
			.visual(projectId, { day, target_id: scan.target_id })
			.then((data) => {
				if (stale) return;
				pairs = data.pairs.filter(
					(p) =>
						p.scan_id === scan.id && p.target_id === scan.target_id && p.before_path && p.after_path
				);
				truncated = data.truncated;
			})
			.catch(() => {
				if (!stale) pairs = [];
			});
		return () => {
			stale = true;
		};
	});
	function show(i: number) {
		index = i;
		open = true;
	}
</script>

{#if pairs.length}
	<Card.Root class="min-w-0 gap-3 p-4">
		<div class="flex flex-wrap items-center justify-between gap-2">
			<div>
				<h3 class="font-semibold">Visual changes</h3>
				<p class="mt-1 text-xs text-muted-foreground">
					Screenshots from the preceding run and this scan · {pairs.filter((p) => p.silent).length} with
					unchanged metadata
				</p>
			</div>
			<Button variant="link" size="sm" onclick={() => show(0)}
				>Compare {pairs.length}{truncated ? '+' : ''} <ChevronRight /></Button
			>
		</div>
		<div class="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr))]">
			{#each pairs.slice(0, 3) as pair, i (pair.id)}
				<button
					class="grid min-w-0 gap-3 rounded-lg border bg-muted/20 p-3 text-left hover:border-primary/50"
					onclick={() => show(i)}
				>
					<span class="flex min-w-0 justify-between gap-2 text-xs"
						><span class="truncate font-mono">{pair.host}</span>
						<span class="shrink-0 text-muted-foreground"
							>{pair.before_status === pair.after_status
								? pair.after_status
									? 'HTTP ' + pair.after_status
									: ''
								: (pair.before_status ?? '—') + ' → ' + (pair.after_status ?? '—')}</span
						>
					</span>
					<span class="relative grid grid-cols-2 gap-2">
						<ScreenshotThumb
							path={pair.before_path}
							interactive={false}
							alt={'Previous capture of ' + pair.host}
							class="aspect-video w-full"
						/>
						<ScreenshotThumb
							path={pair.after_path}
							interactive={false}
							alt={'Current capture of ' + pair.host}
							class="aspect-video w-full"
						/>
						<span class="absolute top-1/2 left-1/2 -translate-1/2 rounded-full border bg-card p-1"
							><ArrowRight class="size-4" /></span
						>
					</span>
					<span class="flex min-w-0 items-center justify-between gap-2 text-xs">
						<span class="truncate"
							>{pair.silent
								? 'Layout changed, same metadata'
								: pair.before_title !== pair.after_title
									? (pair.before_title || 'Untitled') + ' → ' + (pair.after_title || 'Untitled')
									: 'Compare captures'}</span
						><ChevronRight class="size-3.5 shrink-0" />
					</span>
				</button>
			{/each}
		</div>
	</Card.Root>
	{#if open}
		<VisualCompareDialog
			{pairs}
			{index}
			{open}
			onOpenChange={(v) => (open = v)}
			onStep={(d) => (index = Math.max(0, Math.min(index + d, pairs.length - 1)))}
			onOpenHost={(p) => {
				open = false;
				onFilter(exactToken('host', p.host));
			}}
		/>
	{/if}
{/if}
