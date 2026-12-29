<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { ScanRead } from '$lib/types/scan';
	import { completedCensusRuns } from './derive';
	import { goto } from '$app/navigation';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Target from '@lucide/svelte/icons/target';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import { ROUTES } from '$lib/config/routes';
	import { formatCount } from '$lib/utilities/numbers';
	import { formatDateTime, formatShortDate } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { isOpenStatus, SCAN_STATUS_LABEL } from '$lib/utilities/scan-status';
	import type { Facet } from '$lib/utilities/scan-insights';
	import GeographyCard from '$lib/components/scans/results/overview/geography-card.svelte';
	import WidgetIndex from '$lib/components/scans/results/overview/widget-index.svelte';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { riskHeadline, targetReview, type BriefingData } from './briefing';
	import TargetQueue from './target-queue.svelte';

	interface Props extends BriefingData {
		countries: Facet[];
		ipsScanId: string | null;
		history: ScanRead[];
		scanHistory: Snippet;
	}
	let { summary, detail, vulns, cloud, certs, countries, ipsScanId, history, scanHistory }: Props =
		$props();

	const IPS = SURFACE[SurfaceDimension.IPS];
	const FINDINGS = SURFACE[SurfaceDimension.VULNERABILITIES];
	let latest = $derived(summary.latest_scan);
	let risk = $derived(summary.risk);
	let running = $derived(latest && isOpenStatus(latest.status) ? latest : null);
	let headline = $derived(riskHeadline(summary));
	let items = $derived(targetReview({ summary, detail, vulns, cloud, certs }));
	let geography = $derived(countries.map((f) => ({ name: f.value, count: f.count })));
	let geoTotal = $derived(countries.reduce((sum, c) => sum + c.count, 0));
	let ipDate = $derived(
		summary.surface.find((m) => m.key === IPS.key && m.scan_id === ipsScanId)?.observed_at
	);
	let riskDate = $derived(risk.observed_at ? formatShortDate(risk.observed_at) : null);
	let runs = $derived(
		completedCensusRuns(
			history.filter((s) => s.target_id === summary.target_id && s.staged !== false)
		)
	);
	let prior = $derived(
		latest &&
			runs.at(-1)?.id === latest.id &&
			!latest.is_first_scan &&
			runs.at(-2)?.scope === latest.scope
			? runs.at(-2)
			: undefined
	);
	let subline = $derived.by(() => {
		if (risk.scan_id)
			return [
				riskDate ? 'Findings from ' + riskDate : '',
				risk.kev ? plural(risk.kev, 'KEV match', 'KEV matches') + ' across all severities' : '',
				risk.scan_id !== latest?.id ? 'Earlier scan' : ''
			]
				.filter(Boolean)
				.join(' · ');
		if (!latest) return 'No completed scan.';
		return latest.engine_name + ' · ' + SCAN_STATUS_LABEL[latest.status];
	});
	let metrics = $derived([
		{
			label: 'Web inventory',
			value: summary.scans_total || summary.inventory_total ? summary.inventory_total : null,
			href: summary.inventory_total ? ROUTES.target(summary.target_id, 'web-assets') : undefined
		},
		{
			label: 'Open findings',
			value: risk.scan_id ? risk.total : null,
			href: risk.scan_id ? ROUTES.scanTab(risk.scan_id, FINDINGS.tab) : undefined
		},
		{
			label: 'Scan runs',
			value: summary.scans_total,
			href: ROUTES.scansForTarget(summary.target_id)
		}
	]);
</script>

<Card.Root class="grid gap-4 p-5 pb-2 lg:grid-cols-2 lg:items-center">
	<div class="min-w-0">
		<div class="mb-2 flex flex-wrap items-center gap-2 text-sm font-medium">
			<Target class="size-4 text-primary" />Target briefing
			{#if latest && prior}
				<a
					href={ROUTES.compare(latest.id, prior.id)}
					class="border-l pl-3 text-xs font-normal text-muted-foreground hover:text-primary"
				>
					Compare with {formatDateTime(prior.started_at ?? prior.created_at)}
				</a>
			{/if}
			<WidgetIndex scope="target" />
		</div>
		<h2 data-widget="Target briefing" class="text-xl font-semibold tracking-tight xl:text-2xl">
			{headline ??
				(risk.scan_id
					? 'No open vulnerability findings'
					: running
						? 'Scan ' + SCAN_STATUS_LABEL[running.status].toLowerCase()
						: latest
							? summary.surface.find((metric) => metric.key === FINDINGS.key)?.covered === false
								? 'Not scanned'
								: 'Finding data unavailable'
							: 'No scans')}
		</h2>
		<p class="mt-1 text-sm text-muted-foreground">{subline}</p>
		{#if latest || risk.scan_id || summary.inventory_total}
			<div class="mt-3 flex flex-wrap items-center gap-2">
				{#if risk.scan_id && risk.total}
					<Button size="sm" href={ROUTES.scanTab(risk.scan_id, FINDINGS.tab)}
						>Review findings <ArrowRight /></Button
					>
				{:else if summary.inventory_total}
					<Button size="sm" href={ROUTES.target(summary.target_id, 'web-assets')}
						>View inventory <ArrowRight /></Button
					>
				{/if}
				{#if latest}
					<Button variant="ghost" size="sm" href={ROUTES.scan(latest.id)}
						>{running ? 'View progress' : 'Open latest scan'} <ArrowRight /></Button
					>
				{/if}
			</div>
		{/if}
	</div>
	<div class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:border-l lg:pl-6">
		{#each metrics as m (m.label)}
			<svelte:element
				this={m.href ? 'a' : 'div'}
				href={m.href}
				class="min-w-0 {m.href ? 'hover:text-primary' : ''}"
			>
				<span class="text-xs text-muted-foreground">{m.label}</span>
				<p class="text-2xl font-semibold wrap-anywhere tabular-nums">
					{m.value === null ? '—' : formatCount(m.value)}
				</p>
			</svelte:element>
		{/each}
	</div>
	<div class="min-w-0 border-t pt-2 lg:col-span-2">
		{@render scanHistory()}
	</div>
</Card.Root>
{#if items.length || geography.length}
	<div
		class="grid items-stretch gap-4 {items.length && geography.length
			? 'lg:grid-cols-[minmax(0,1.84fr)_minmax(19rem,1fr)]'
			: ''}"
	>
		{#if items.length}
			<TargetQueue {items} targetId={summary.target_id} />
		{/if}
		{#if geography.length && ipsScanId}
			{@const scanId = ipsScanId}
			<GeographyCard
				wide={!items.length}
				{geography}
				total={geoTotal}
				observed={ipDate}
				ready
				onPick={(code) =>
					goto(
						ROUTES.scanTab(
							scanId,
							IPS.tab,
							code ? { [IPS.queryParam]: 'country:' + code } : undefined
						)
					)}
			/>
		{/if}
	</div>
{/if}
