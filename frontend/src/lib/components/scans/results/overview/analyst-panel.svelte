<script lang="ts">
	import WidgetIndex from './widget-index.svelte';
	import FindingEvidence from './finding-evidence.svelte';
	import { MediaQuery, SvelteMap } from 'svelte/reactivity';
	import ScanLine from '@lucide/svelte/icons/scan-line';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE, SurfaceDimension, type ResultTab } from '$lib/config/surface';
	import {
		CheckSort,
		FindingSort,
		FindingTimelineMode,
		PRESENT_STATES
	} from '$lib/config/timeline';
	import { vulnerabilitiesApi } from '$lib/api/vulnerabilities';
	import { compareApi } from '$lib/api/compare';
	import type { ScanComparison } from '$lib/types/compare';
	import {
		compileVulnQuery,
		emptyVulnQuery,
		type ScanVulnerabilities,
		type VulnerabilityRead
	} from '$lib/utilities/vulns';
	import type { FindingTimelineResult } from '$lib/types/timeline';
	import type { ScanRead } from '$lib/types/scan';
	import type { InsightTally } from '$lib/utilities/scan-insights';
	import { formatCount } from '$lib/utilities/numbers';
	import { formatDateTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { targetAssetNoun } from '$lib/types/target';
	import ScanTrendSparkline from '../../scan-trend-sparkline.svelte';
	import HistoryPopover from './history-popover.svelte';
	import GeoPanel from './geo-panel.svelte';
	import ReviewQueue from './review-queue.svelte';
	import FollowUp from './follow-up.svelte';
	import FindingFlow from './finding-flow.svelte';
	import {
		PREVIEW_LIMIT,
		WINDOW,
		completePair,
		gaps,
		previewScope,
		priorityOrder,
		reviewRow,
		scanHistory,
		spreadOf,
		transitions,
		visible
	} from './review';

	interface Props {
		scan: ScanRead;
		projectId: string;
		history: ScanRead[];
		historyLoaded: boolean;
		vulns: ScanVulnerabilities | null;
		geography: InsightTally[];
		geoTotal: number;
		ready: boolean;
		active: boolean;
		vulnsReady: boolean;
		onBrowse: () => void;
		counts: {
			assets: number;
			ips: number;
			ports: number;
			endpoints: number;
			live: number | null;
			resolved: number | null;
			networks: number | null;
			input: number | null;
			sensitive: number | null;
		};
		onTab: (tab: ResultTab, filter?: string) => void;
		onCompare: (data: ScanComparison | null) => void;
	}
	let {
		scan,
		projectId,
		history,
		historyLoaded,
		vulns,
		geography,
		geoTotal,
		ready,
		active,
		vulnsReady,
		onBrowse,
		counts,
		onTab,
		onCompare
	}: Props = $props();
	let timeline = $state.raw<FindingTimelineResult | null>(null);
	let checks = $state.raw<FindingTimelineResult | null>(null);
	let fallback = $state.raw<VulnerabilityRead[]>([]);
	let comparison = $state.raw<ScanComparison | null>(null);
	let failed = $state(false);
	let loading = $state(true);
	let review = $state<ReviewQueue>();
	let followUp = $state<FollowUp>();
	const wide = new MediaQuery('(min-width: 640px)');
	let runs = $derived(scanHistory(history, scan));
	let previous = $derived(scan.is_first_scan || scan.staged === false ? undefined : runs.at(-2));
	let baseline = $derived(scan.is_first_scan === true || timeline?.scans.length === 1);
	let large = $derived((vulns?.total ?? scan.vulnerabilities_found) > PREVIEW_LIMIT);
	let capped = $derived(large || (!!timeline && timeline.total > timeline.items.length));
	let confirmed = $derived(
		comparison?.dimensions.find((d) => d.dimension === SurfaceDimension.VULNERABILITIES)?.verdict
			.confirmed
	);
	let comparable = $derived(
		historyLoaded &&
			!baseline &&
			confirmed !== false &&
			(!previous || (comparison && previous.id === timeline?.scans.at(-2)?.id))
	);
	let flow = $derived(comparable && !capped ? transitions(timeline, scan.id, vulns?.total) : null);
	let dropped = $derived(gaps(vulns));
	let critical = $derived(vulns?.by_severity.find((s) => s.severity === 'critical')?.count ?? 0);
	let currentChecks = $derived(
		comparable &&
			checks &&
			checks.scans.at(-2)?.id === timeline?.scans.at(-2)?.id &&
			completePair(checks.scans, scan.id)
			? checks.checks
			: []
	);
	let growing = $derived(
		currentChecks
			.filter((c) => spreadOf(c))
			.sort((a, b) => b.cells.at(-1)!.delta - a.cells.at(-1)!.delta)
	);
	let rows = $derived.by(() => {
		const byTemplate = new Map(currentChecks.map((c) => [c.template_id, c]));
		const lives = timeline?.items.filter(visible) ?? [];
		const byKey = new Map(
			lives
				.filter((l) => l.finding.scan_id === scan.id && PRESENT_STATES.includes(l.state))
				.map((l) => [l.finding.fingerprint, l])
		);
		const obs = new SvelteMap(fallback.map((f) => [f.fingerprint, f]));
		for (const [key, life] of byKey) obs.set(key, life.finding);
		return [...obs.values()]
			.map((f) => reviewRow(f, baseline, byKey.get(f.fingerprint), byTemplate.get(f.template_id)))
			.sort(priorityOrder);
	});
	let headline = $derived(
		critical
			? plural(critical, 'critical finding', 'critical findings')
			: vulns?.total && !vulns.ran
				? plural(vulns.total, 'finding')
				: vulns?.headline ||
					(scan.is_first_scan
						? 'Baseline scan'
						: plural(counts.assets, 'web asset', 'web assets') + ' recorded')
	);
	let subline = $derived.by(() => {
		if (flow) {
			const returned = flow.returned.filter((x) => x.finding.severity === 'critical').length;
			const first = flow.first.filter((x) => x.finding.severity === 'critical').length;
			if (critical && first + returned)
				return [
					first ? first + ' new' : '',
					returned ? returned + ' returned' : '',
					critical > first + returned ? critical - first - returned + ' previously observed' : ''
				]
					.filter(Boolean)
					.join(' · ');
		}
		if (critical && vulns?.kev_count)
			return plural(vulns.kev_count, 'finding') + ' linked to CISA KEV across all severities.';
		if (vulns?.total && !vulns.ran)
			return plural(vulns.affected_hosts, 'affected host') + ' · Check coverage unavailable';
		return vulns?.headline_detail || (baseline ? 'First completed scan for this target.' : null);
	});

	let attempt = $state(0);

	$effect(() => {
		const before = previous?.id;
		if (!historyLoaded || !before) return;
		let stale = false;
		void compareApi
			.comparison(projectId, scan.id, before)
			.then((result) => {
				if (!stale && result.current.scan_id === scan.id && result.baseline.scan_id === before) {
					comparison = result;
					onCompare(result);
				}
			})
			.catch(() => {
				if (!stale) {
					comparison = null;
					onCompare(null);
				}
			});
		return () => {
			stale = true;
		};
	});

	$effect(() => {
		void attempt;
		if (!vulnsReady) return;
		if (!vulns?.ran && !vulns?.total && !scan.vulnerabilities_found) {
			loading = false;
			return;
		}
		const pid = projectId,
			id = scan.id,
			expected = vulns?.total ?? scan.vulnerabilities_found;
		let stale = false;
		loading = true;
		failed = false;
		const base = compileVulnQuery(emptyVulnQuery(), FindingSort.SEVERITY, 1, 0, PREVIEW_LIMIT);

		const preview = expected > PREVIEW_LIMIT;
		async function currentPage() {
			const current = await vulnerabilitiesApi
				.search(pid, id, { ...base, sort: 'risk', order: 'desc' })
				.catch(() => null);
			if (stale) return;
			fallback = current?.items.filter((f) => f.scan_id === id) ?? [];
			failed = !current || !!current.error;
		}
		async function load() {
			// Large runs exceed the timeline's fingerprint limit. Show the ranked
			// findings first, then fetch just their history across the same window.
			let scope;
			if (preview) {
				await currentPage();
				if (stale) return;
				loading = false;
				if (!fallback.length) return;
				scope = previewScope(fallback);
			}
			const filter = {
				...base,
				mode: FindingTimelineMode.LIFESPANS,
				window: WINDOW,
				flag: null,
				ids: scope?.ids
			};
			const result = await vulnerabilitiesApi.timeline(pid, id, filter).catch(() => null);
			if (stale) return;
			const ok = result && !result.error && result.scans.at(-1)?.id === id;
			timeline = ok ? result : null;
			if (!preview) {
				const found = ok
					? result.items.filter(
							(l) => visible(l) && l.finding.scan_id === id && PRESENT_STATES.includes(l.state)
						).length
					: 0;
				if (found < expected) await currentPage();
				else {
					fallback = [];
					failed = !ok;
				}
				if (stale) return;
				loading = false;
			}
			if (ok && completePair(result.scans, id) && expected > 0) {
				// A spread count must include every host for each displayed check.
				const byCheck = await vulnerabilitiesApi
					.timeline(pid, id, {
						...base,
						templates: scope?.templates ?? [],
						sort: CheckSort.HOSTS,
						order: 'desc',
						mode: FindingTimelineMode.CHECKS,
						window: WINDOW,
						flag: null
					})
					.catch(() => null);
				if (!stale) checks = byCheck?.error ? null : byCheck;
			}
		}
		void load();
		return () => {
			stale = true;
		};
	});

	let metrics = $derived([
		{
			dimension: SurfaceDimension.WEB_ASSETS,
			count: counts.assets,
			field: 'subdomains_found',
			note: [
				counts.resolved != null ? formatCount(counts.resolved) + ' resolved' : '',
				counts.live != null ? formatCount(counts.live) + ' live' : ''
			]
				.filter(Boolean)
				.join(' · ')
		},
		{
			dimension: SurfaceDimension.ENDPOINTS,
			count: counts.endpoints,
			field: 'endpoints_found',
			note:
				counts.input != null
					? formatCount(counts.input) + (counts.input === 1 ? ' takes input' : ' take input')
					: ''
		},
		{
			dimension: SurfaceDimension.SERVICES,
			count: counts.ports,
			field: 'open_ports_found',
			note: counts.sensitive != null ? plural(counts.sensitive, 'sensitive port') : ''
		},
		{
			dimension: SurfaceDimension.IPS,
			count: counts.ips,
			field: 'ips_found',
			note: [
				counts.networks ? plural(counts.networks, 'network') : '',
				geography.length ? plural(geography.length, 'country', 'countries') : ''
			]
				.filter(Boolean)
				.join(' · ')
		}
	] as const);
</script>

<Card.Root class="grid gap-4 p-5 lg:grid-cols-[1fr_1fr] lg:items-center">
	<div class="min-w-0">
		<div class="mb-2 flex flex-wrap items-center gap-2 text-sm font-medium">
			<ScanLine class="size-4 text-primary" />Scan briefing
			{#if previous}<a
					href={ROUTES.compare(scan.id, previous.id)}
					class="border-l pl-3 text-xs font-normal text-muted-foreground hover:text-primary"
					>Compare with {formatDateTime(previous.started_at ?? previous.created_at)}</a
				>{/if}
			<WidgetIndex {onBrowse} />
		</div>
		<h2 data-widget="Scan briefing" class="text-xl font-semibold tracking-tight xl:text-2xl">
			{headline}
		</h2>
		{#if subline}<p class="mt-1 text-sm text-muted-foreground">{subline}</p>{/if}
		<div class="mt-3 flex flex-wrap items-center gap-2">
			{#if rows.length}<Button size="sm" onclick={() => review?.start()}
					>Review findings <ArrowRight /></Button
				>
			{:else if loading}<Skeleton class="h-8 w-32" />
			{:else if vulns?.ran}<Button
					size="sm"
					variant="outline"
					onclick={() => onTab('vulnerabilities')}>View findings <ArrowRight /></Button
				>
			{:else if scan.new_subdomains}<Button size="sm" onclick={() => onTab('web-assets', 'is:new')}
					>View new assets <ArrowRight /></Button
				>{/if}
			{#if flow}<Button variant="ghost" size="sm" onclick={() => followUp?.outcomes()}
					>Check fixes</Button
				>{/if}
			{#if vulns?.targets_dropped}<Button
					variant="ghost"
					size="sm"
					class="text-warning"
					onclick={() => followUp?.coverage()}
					><TriangleAlert />{plural(vulns.targets_dropped, 'host', 'hosts')} missed checks</Button
				>{/if}
		</div>
	</div>
	{#if flow && timeline}
		<FindingFlow
			{flow}
			prior={timeline.scans.at(-2)!}
			onPick={(label, items) => followUp?.inspect(label, items)}
		/>
	{:else}
		<div class="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:border-l lg:pl-6">
			{#each [['Web assets', counts.assets], ['Findings', vulns?.ran || vulns?.total ? vulns.total : null], ['Affected hosts', vulns?.affected_hosts ?? null]] as [label, n] (label)}
				<div>
					<span class="text-xs text-muted-foreground">{label}</span>
					<p class="text-2xl font-semibold tabular-nums">
						{typeof n === 'number' ? formatCount(n) : '—'}
					</p>
				</div>
			{/each}
			{#if comparison && comparison.comparability !== 'like_for_like'}<p
					class="col-span-full text-xs text-muted-foreground"
				>
					{comparison.summary}
				</p>{/if}
		</div>
	{/if}
</Card.Root>
<div
	class="grid items-stretch gap-4 {geography.length
		? 'lg:grid-cols-[minmax(0,1.84fr)_minmax(19rem,1fr)]'
		: ''}"
>
	<ReviewQueue
		bind:this={review}
		{rows}
		{loading}
		{failed}
		{baseline}
		{vulns}
		scanId={scan.id}
		scans={timeline?.scans ?? []}
		limited={capped || (vulns?.total ?? 0) > rows.length}
		onRetry={() => attempt++}
		{onTab}
	/>
	{#if geography.length}
		<Card.Root class="gap-1 py-0">
			<div class="px-5 pt-4">
				<h3 class="font-semibold">IP geography</h3>
				<p class="text-xs text-muted-foreground">
					{plural(geoTotal, 'IP address', 'IP addresses')} · {plural(
						geography.length,
						'country',
						'countries'
					)}
				</p>
			</div>
			<GeoPanel
				{geography}
				total={geoTotal}
				unfinished={false}
				{ready}
				class="grow gap-2 pt-0"
				onPick={(code) => onTab('ips', code ? 'country:' + code : '')}
			/>
		</Card.Root>
	{/if}
</div>
<div class="grid grid-cols-2 gap-3 xl:grid-cols-4">
	{#each metrics as metric (metric.dimension)}
		{@const spec = SURFACE[metric.dimension]}
		{@const delta = comparison?.dimensions.find((d) => d.dimension === metric.dimension)}
		{@const trend = runs.map((r) => r[metric.field])}
		<button
			type="button"
			data-widget={spec.label}
			class="group flex min-w-0 flex-col rounded-xl border bg-card text-left transition-colors hover:border-primary/50"
			onclick={() => onTab(spec.tab)}
		>
			<span class="flex w-full items-center gap-2 px-4 pt-4 text-xs font-medium sm:text-sm"
				><spec.icon class="size-4 text-muted-foreground" />{spec.label}<ArrowUpRight
					class="ml-auto hidden size-4 text-muted-foreground group-hover:text-primary sm:block"
				/></span
			>
			<span
				class="flex w-full flex-wrap items-center justify-between gap-1 px-4 py-1.5 text-2xl font-semibold tracking-tight tabular-nums sm:text-3xl"
				>{formatCount(metric.count)}
				{#if active && wide.current && trend.length > 1 && trend.some(Boolean)}<ScanTrendSparkline
						values={trend}
						label={spec.label}
						class="w-1/3"
					/>{/if}
			</span>
			<span class="mb-3 px-4 text-xs text-muted-foreground">
				{#if delta?.verdict.confirmed}<span class="text-info"
						>{formatCount(delta.appeared)} new</span
					>
					· {formatCount(delta.disappeared)} not seen
				{:else if delta && !delta.verdict.confirmed}Coverage differs
				{:else if metric.dimension === SurfaceDimension.WEB_ASSETS && scan.new_subdomains != null && scan.gone_subdomains != null && !baseline && !previous}{scan.new_subdomains}
					new · {scan.gone_subdomains} not seen
				{:else}{baseline ? 'Baseline' : 'This scan'}{/if}</span
			>
			<span
				class="mt-auto flex w-full items-center justify-between gap-1 rounded-b-xl border-t bg-muted/20 px-4 py-2 text-xs text-muted-foreground"
				>{metric.note || 'View results'}<ArrowRight class="size-3.5 shrink-0 text-primary" /></span
			>
		</button>
	{/each}
</div>
<FollowUp
	bind:this={followUp}
	{flow}
	{dropped}
	{vulns}
	{growing}
	{scan}
	{onTab}
	checksLimited={large || (!!checks && checks.total > checks.checks.length)}
/>
{#if !loading && !failed && rows.length && rows.length === vulns?.total}
	<FindingEvidence
		{rows}
		filter={(q) => onTab('vulnerabilities', q)}
		inspect={(row, list) => review?.pick(row, list)}
	/>
{/if}
<div class="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
	<span
		>{baseline
			? 'Baseline scan'
			: (comparison?.summary ?? 'Inventory trends use completed runs up to this scan.')}</span
	>
	{#if runs.length > 1}<HistoryPopover
			history={runs}
			current={scan}
			nounPlural={targetAssetNoun()}
		/>{/if}
</div>
