<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import History from '@lucide/svelte/icons/history';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { MediaQuery } from 'svelte/reactivity';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import ScanTrendSparkline from '$lib/components/scans/scan-trend-sparkline.svelte';
	import { formatCount } from '$lib/utilities/numbers';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE_ORDER, SurfaceDimension } from '$lib/config/surface';
	import { formatDayOrDate, relativeTime } from '$lib/utilities/dates';
	import { isLiveStatus, isOpenStatus, SCAN_STATUS_LABEL } from '$lib/utilities/scan-status';
	import type { ScanRead, ScanStatus } from '$lib/types/scan';
	import type { SurfaceMetric, TargetSummaryRead } from '$lib/types/target-summary';
	import type { LiveRun } from '$lib/stores/live-scans.svelte';
	import { completedCensusRuns } from './derive';

	interface Props {
		targetId: string;
		active: boolean;
		summary: TargetSummaryRead | null;
		loading: boolean;
		failed?: boolean;
		history: ScanRead[];
		run: LiveRun | undefined;
	}
	let { targetId, active, summary, loading, failed = false, history, run }: Props = $props();
	const wide = new MediaQuery('(min-width: 640px)');
	let latest = $derived(summary?.latest_scan);
	let runs = $derived(completedCensusRuns(history));
	let tiles = $derived(
		SURFACE_ORDER.map((spec) => {
			const metric = summary?.surface.find((m) => m.key === spec.key);
			const column = spec.countColumns[0];
			// Older observations stop at their source run, even if newer scans skipped this dimension.
			const end = runs.findIndex((s) => s.id === metric?.scan_id);
			const values =
				column && metric?.covered && end > 0
					? runs.slice(0, end + 1).map((s) => Number(s[column] ?? 0))
					: [];
			return { spec, metric, values };
		})
	);
	function note(m: SurfaceMetric) {
		if (!m.covered) return 'Not scanned';
		if (m.scan_status && isOpenStatus(m.scan_status as ScanStatus)) return 'Results so far';
		if (m.added != null && m.gone != null)
			return formatCount(m.added) + ' new · ' + formatCount(m.gone) + ' not seen';
		if (m.key === SurfaceDimension.SERVICES && summary?.sensitive_services)
			return formatCount(summary.sensitive_services) + ' sensitive';
		if (m.key === SurfaceDimension.VULNERABILITIES && summary?.risk.actionable)
			return formatCount(summary.risk.actionable) + ' actionable';
		if (m.delta != null)
			return m.delta === 0
				? 'No change'
				: (m.delta > 0 ? '+' : '') + formatCount(m.delta) + ' since prior run';
		return m.previous === null ? 'First observation' : 'View results';
	}
</script>

{#if loading && !summary}
	<Skeleton class="h-44 rounded-xl" />
{:else if summary?.scans_total}
	<div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
		{#each tiles as { spec, metric, values } (spec.key)}
			{#if metric}
				{@const href =
					metric.covered && metric.scan_id ? ROUTES.scanTab(metric.scan_id, spec.tab) : undefined}
				<svelte:element
					this={href ? 'a' : 'div'}
					{href}
					data-widget={spec.key === SurfaceDimension.SERVICES ? 'Service count' : spec.label}
					class="group flex min-w-0 flex-col rounded-xl border bg-card text-left transition-colors {href
						? 'hover:border-primary/50'
						: ''}"
				>
					<span class="flex items-center gap-2 px-4 pt-4 text-xs font-medium sm:text-sm">
						<spec.icon class="size-4 shrink-0 text-muted-foreground" />{spec.label}
						{#if href}<ArrowUpRight
								class="ml-auto hidden size-4 text-muted-foreground group-hover:text-primary sm:block"
							/>{/if}
					</span>
					<span
						class="flex w-full flex-wrap items-center justify-between gap-1 px-4 py-1.5 text-2xl font-semibold tracking-tight wrap-anywhere tabular-nums sm:text-3xl"
					>
						{metric.value == null ? '—' : formatCount(metric.value)}
						{#if active && wide.current && values.length > 1 && values.some(Boolean)}
							<ScanTrendSparkline {values} label={spec.label} class="w-1/3" />
						{/if}
					</span>
					<span class="mb-3 px-4 text-xs text-muted-foreground">{note(metric)}</span>
					<span
						class="mt-auto flex items-center justify-between gap-1 rounded-b-xl border-t bg-muted/20 px-4 py-2 text-xs text-muted-foreground"
					>
						{#if metric.observed_at}{metric.current ? 'Latest ·' : 'As of'}
							{formatDayOrDate(metric.observed_at)}
						{:else}{href ? 'View results' : 'No observations'}{/if}
						{#if href}<ArrowRight class="size-3.5 shrink-0 text-primary" />{/if}
					</span>
				</svelte:element>
			{/if}
		{/each}
		<a
			data-widget="Scan runs"
			href={ROUTES.scansForTarget(targetId)}
			class="group flex min-w-0 flex-col rounded-xl border bg-card hover:border-primary/50"
		>
			<span class="flex items-center gap-2 px-4 pt-4 text-xs font-medium sm:text-sm"
				><History class="size-4 text-muted-foreground" />Scan runs<ArrowUpRight
					class="ml-auto hidden size-4 text-muted-foreground group-hover:text-primary sm:block"
				/></span
			>
			<span class="px-4 py-1.5 text-2xl font-semibold tracking-tight tabular-nums sm:text-3xl"
				>{formatCount(summary.scans_total)}</span
			>
			<span class="mb-3 truncate px-4 text-xs text-muted-foreground">
				{#if latest}{SCAN_STATUS_LABEL[latest.status]} · {isLiveStatus(latest.status)
						? (run?.stage?.title ?? latest.engine_name)
						: relativeTime(latest.completed_at ?? latest.started_at ?? latest.created_at)}{/if}
			</span>
			<span
				class="mt-auto flex items-center justify-between gap-1 rounded-b-xl border-t bg-muted/20 px-4 py-2 text-xs text-muted-foreground"
				>All scans<ArrowRight class="size-3.5 shrink-0 text-primary" /></span
			>
		</a>
	</div>
{:else if failed}
	<div class="flex items-center gap-2 rounded-xl border border-dashed px-4 py-3">
		<TriangleAlert class="size-4 shrink-0 text-warning" />
		<p class="text-sm text-muted-foreground">Summary not loaded</p>
	</div>
{/if}
