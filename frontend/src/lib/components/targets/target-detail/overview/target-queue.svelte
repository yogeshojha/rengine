<script lang="ts">
	import { safeHref } from '$lib/utilities/links';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Plus from '@lucide/svelte/icons/plus';
	import ShieldAlert from '@lucide/svelte/icons/shield-alert';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import { ROUTES } from '$lib/config/routes';
	import { formatDayOrDate, formatDateTime } from '$lib/utilities/dates';
	import type { TargetReviewItem } from './briefing';

	let { items, targetId }: { items: TargetReviewItem[]; targetId: string } = $props();

	const tones = {
		critical: 'text-sev-critical-ink bg-sev-critical-wash',
		high: 'text-sev-high-ink bg-sev-high-wash',
		warning: 'text-warning bg-warning/10',
		info: 'text-info bg-info/10'
	};
	const icons = { Exposure: ShieldAlert, Changes: Plus, Coverage: TriangleAlert };
	const tabs = ['All', 'Exposure', 'Changes', 'Coverage'] as const;
	const size = 5;
	let filter = $state<(typeof tabs)[number]>('All');
	let offset = $state(0);
	let groups = $derived({
		All: items,
		Exposure: items.filter((r) => r.group === 'Exposure'),
		Changes: items.filter((r) => r.group === 'Changes'),
		Coverage: items.filter((r) => r.group === 'Coverage')
	});
	let active = $derived(groups[filter].length ? filter : 'All');
	let rows = $derived(groups[active]);
	let start = $derived(offset < rows.length ? offset : 0);
</script>

<Card.Root class="min-w-0 gap-0 overflow-hidden py-0">
	<div class="flex flex-wrap items-center justify-between gap-3 p-4">
		<div>
			<h3 class="font-semibold tracking-tight">Review queue</h3>
			<p class="mt-0.5 text-xs text-muted-foreground">Highlights from scans and lookups</p>
		</div>
		<div class="flex flex-wrap rounded-lg border bg-background p-0.5 text-xs">
			{#each tabs as tab (tab)}
				{#if groups[tab].length}
					<button
						type="button"
						aria-pressed={tab === active}
						onclick={() => {
							filter = tab;
							offset = 0;
						}}
						class="rounded-md px-2 py-1.5 font-medium text-muted-foreground hover:text-foreground aria-pressed:bg-muted aria-pressed:text-foreground"
					>
						{tab} <span class="text-muted-foreground tabular-nums">{groups[tab].length}</span>
					</button>
				{/if}
			{/each}
		</div>
	</div>
	<div class="@container">
		<div class="line hidden border-y bg-muted/40 py-2 text-xs text-muted-foreground @lg:grid">
			<span>Type</span><span>Review item</span><span>Why now</span><span class="hidden @2xl:block"
				>Observed</span
			>
		</div>
		{#each rows.slice(start, start + size) as row (row)}
			{@const Icon = icons[row.group]}
			<a
				href={safeHref(row.href)}
				class="line grid border-b py-3 text-left transition-colors hover:bg-muted/50"
			>
				<span
					class="inline-flex w-fit items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium {tones[
						row.tone
					]}"
				>
					<span class="size-1.5 rounded-full bg-current"></span>{row.area}
				</span>
				<span class="col-span-full row-start-2 grid min-w-0 gap-0.5 @lg:col-auto @lg:row-auto">
					<span class="text-sm font-medium wrap-anywhere @lg:truncate" title={row.title}
						>{row.title}</span
					>
					<span class="flex min-w-0 items-center gap-2 text-xs text-muted-foreground">
						<span class="truncate" title={row.detail}>{row.detail}</span>
						{#if row.observed}<span class="ml-auto shrink-0 tabular-nums @2xl:hidden"
								>{formatDayOrDate(row.observed)}</span
							>{/if}
					</span>
				</span>
				<span
					class="flex items-center gap-1.5 text-xs font-medium {row.group === 'Changes' ||
					row.reason === 'First seen'
						? 'text-info'
						: row.reason === 'Listed in KEV' || row.group === 'Coverage'
							? 'text-warning'
							: 'text-muted-foreground'}"><Icon class="size-3.5 shrink-0" />{row.reason}</span
				>
				<span
					class="hidden text-xs whitespace-nowrap text-muted-foreground tabular-nums @2xl:block"
					title={row.observed ? formatDateTime(row.observed) : undefined}
					>{row.observed ? formatDayOrDate(row.observed) : '—'}</span
				>
				<ChevronRight class="size-4 text-muted-foreground" />
			</a>
		{/each}
	</div>
	<div class="mt-auto flex flex-wrap items-center justify-between gap-2 px-4 py-3">
		<div class="flex items-center gap-2 text-xs text-muted-foreground tabular-nums">
			{start + 1}–{Math.min(start + size, rows.length)} of {rows.length}
			{#if rows.length > size}
				<Button
					variant="outline"
					class="size-7"
					aria-label="Previous page"
					disabled={start === 0}
					onclick={() => (offset = start - size)}><ChevronLeft /></Button
				>
				<Button
					variant="outline"
					class="size-7"
					aria-label="Next page"
					disabled={start + size >= rows.length}
					onclick={() => (offset = start + size)}><ChevronRight /></Button
				>
			{/if}
		</div>
		<Button variant="link" size="sm" href={ROUTES.scansForTarget(targetId)}
			>All scans <ArrowRight /></Button
		>
	</div>
</Card.Root>

<style>
	.line {
		grid-template-columns: 5.6rem minmax(0, 1fr) 1rem;
		gap: 0.65rem;
		padding-inline: 1rem;
		align-items: center;
	}
	@container (min-width:32rem) {
		.line {
			grid-template-columns: 5.6rem minmax(0, 1fr) 8rem 1rem;
		}
	}
	@container (min-width:42rem) {
		.line {
			grid-template-columns: 5.6rem minmax(0, 1fr) 8rem 5.6rem 1rem;
		}
	}
</style>
