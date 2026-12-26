<script lang="ts">
	import { CERT_FILTER } from './posture-panel.svelte';
	import type { SubdomainInsights } from '$lib/utilities/scan-insights';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { plural, pluralWord } from '$lib/utilities/strings';
	import { onMount } from 'svelte';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Smartphone from '@lucide/svelte/icons/smartphone';
	import Bot from '@lucide/svelte/icons/bot';
	import * as Card from '$lib/components/ui/card';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { Button } from '$lib/components/ui/button';
	import MobileAppsCell from '$lib/components/targets/target-detail/overview/mobile-apps-cell.svelte';
	import MobileAppsStrip from '$lib/components/scans/compare/mobile-apps-strip.svelte';
	import PlatformIcon from '$lib/components/icons/platform-icon.svelte';
	import { ApiError } from '$lib/api/client';
	import { targetsApi } from '$lib/api/targets';
	import { softwareApi, servicesApi, secretsApi } from '$lib/api/scan-results';
	import { interestApi } from '$lib/api/interest';
	import { notesApi } from '$lib/api/notes';
	import { cloudStorageApi } from '$lib/api/cloud-storage';

	import type { MobileAppsReport } from '$lib/types/mobile-apps';
	import type { ScanRead } from '$lib/types/scan';
	import type { ScanComparison } from '$lib/types/compare';
	import { mobileAppsApplies, type TargetType } from '$lib/types/target';
	import { SCAN_TAB_DEFS, NOTES_TAB, type ScanTab } from '$lib/config/scan-tabs';
	import { MOBILE_APPS_TAB } from '$lib/config/mobile-apps';
	import { INTEREST_TAB } from '$lib/config/interest';
	import { CLOUD_STORAGE_TAB } from '$lib/config/cloud-storage';
	import { CORRELATION_TAB } from '$lib/config/correlation';
	import { ROUTES } from '$lib/config/routes';
	import { formatDateTime } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		scan: ScanRead;
		projectId: string;
		comparison: ScanComparison | null;
		insights: SubdomainInsights | null;
		isDomain: boolean;
		httpServices: number | null;
		browse: boolean;
		cloudPlanned: boolean;
		onTab: (tab: ScanTab, filter?: string) => void;
	}
	let {
		scan,
		projectId,
		comparison,
		browse,
		cloudPlanned,
		insights,
		isDomain,
		httpServices,
		onTab
	}: Props = $props();
	type Tile = {
		label: string;
		tab: ScanTab;
		count: number;
		unit: string;
		facts: [string, number | string][];
	};
	let container: HTMLElement;
	let ready = $state(false);
	let visible = $derived(ready || browse);
	let loading = $state(true);
	let cards = $state<Tile[]>([]);
	let apps = $state.raw<MobileAppsReport | null>(null);
	let missing = $state<string[]>([]);
	let revision = $state(0);
	let appApplicable = $derived(mobileAppsApplies(scan.execution_config.target_type as TargetType));
	let changes = $derived(apps?.changes.filter((c) => c.scan_id === scan.id) ?? []);
	let appUrl = $derived(ROUTES.target(scan.target_id, MOBILE_APPS_TAB));

	onMount(() => {
		const observer = new IntersectionObserver(
			(entries) => {
				if (entries.some((e) => e.isIntersecting)) {
					ready = true;
					observer.disconnect();
				}
			},
			{ rootMargin: '500px' }
		);
		observer.observe(container);
		return () => observer.disconnect();
	});

	$effect(() => {
		if (!visible) return;
		void revision;
		const id = scan.id,
			pid = projectId,
			tid = scan.target_id;
		const web = !!scan.subdomains_found;
		const services = !!(scan.http_assets_found || scan.open_ports_found);
		const mobile = appApplicable;
		const cloud = cloudPlanned;
		let stale = false;
		loading = true;
		missing = [];
		cards = [];
		apps = null;
		async function tile(label: string, run: () => Promise<Omit<Tile, 'label'> | null>) {
			try {
				const t = await run();
				if (!stale && t) cards.push({ ...t, label });
			} catch {
				if (!stale) missing.push(label);
			}
		}
		async function load() {
			await Promise.all([
				mobile &&
					targetsApi
						.getMobileApps(tid)
						.then((data) => {
							if (!stale) apps = data;
						})
						.catch((e) => {
							if (!stale && !(e instanceof ApiError && e.status === 404))
								missing.push('Mobile apps');
						}),
				web &&
					tile('Exposures', async () => {
						const page = await interestApi.scan(id, { limit: 1, offset: 0 });
						const s = page.summary;
						return {
							tab: INTEREST_TAB,
							count: s.total,
							unit: pluralWord(s.total, 'web asset'),
							facts: [
								['Critical', s.bands.critical ?? 0],
								['High', s.bands.high ?? 0],
								['Notable', s.bands.notable ?? 0]
							]
						};
					}),
				services &&
					tile('Software CVEs', async () => {
						const s = await softwareApi.coverage(pid, id);
						return {
							tab: 'software',
							count: s.findings,
							unit:
								pluralWord(s.findings, 'match', 'matches') +
								(s.capped_at != null ? ' · capped' : ''),
							facts: [
								['Components', s.components],
								['Mapped', s.mapped],
								['Feed', !s.feed_ready ? 'Unavailable' : s.stale ? 'Stale' : 'Ready']
							]
						};
					})
			]);
			if (stale) return;
			await Promise.all([
				tile('Secrets', async () => {
					const s = await secretsApi.coverage(pid, id);
					if (!s.ran && !s.secrets) return null;
					return {
						tab: 'secrets',
						count: s.secrets,
						unit: pluralWord(s.secrets, 'match', 'matches') + (s.partial ? ' · partial' : ''),
						facts: [
							['Exposed', s.exposed],
							['Documents read', s.documents_read],
							['Detectors', s.detectors]
						]
					};
				}),
				cloud &&
					tile('Cloud storage', async () => {
						const s = await cloudStorageApi.scan(pid, id);
						if (!s.covered && !s.total) return null;
						return {
							tab: CLOUD_STORAGE_TAB,
							count: s.total,
							unit: pluralWord(s.total, 'bucket'),
							facts: [
								['Open access', s.open_count],
								['Providers', Object.keys(s.provider_counts).length],
								['Candidates', s.candidates ?? '—']
							]
						};
					}),
				services &&
					tile('AI services', async () => {
						const s = await servicesApi.ai(pid, id);
						if (!s.evaluated) return null;
						return {
							tab: 'services',
							count: s.found,
							unit: 'detected',
							facts: [
								['Evaluated', s.evaluated],
								['Listed models', s.models_listed],
								...s.services.slice(0, 1).map((c) => [c.label, c.count] as [string, number])
							]
						};
					})
			]);
			if (stale) return;
			await tile('Run notes', async () => {
				const data = await notesApi.list(pid, { scan_id: id, page: 1, size: 3 });
				return {
					tab: NOTES_TAB,
					count: data.total,
					unit: pluralWord(data.total, 'note'),
					facts: data.items.map((n) => [n.title || n.asset_label || 'Scan note', n.author ?? ''])
				};
			});
			if (!stale) loading = false;
		}
		void load();
		return () => {
			stale = true;
		};
	});
	const stat = (key: string) => insights?.surface.find((s) => s.key === key)?.value;
	let reach = $derived([
		{ label: 'Resolved', value: isDomain ? stat('resolved') : null, query: 'is:resolved' },
		{ label: 'Answering HTTP', value: stat('web'), query: 'is:web' },
		{ label: 'Live web assets', value: stat('live'), query: 'is:live' }
	]);
	const cert = (key: string) => insights?.cert_buckets.find((b) => b.key === key)?.count ?? 0;
	let deadlines = $derived([
		{ label: 'Expired', value: cert('expired'), query: CERT_FILTER.expired },
		{ label: 'Within 7 days', value: cert('week'), query: CERT_FILTER.week },
		{ label: '7 to 30 days', value: cert('month'), query: CERT_FILTER.month }
	]);
	const order = [
		'Exposures',
		'Software CVEs',
		'Secrets',
		'Cloud storage',
		'AI services',
		'Correlation',
		'Run notes'
	];
	// Insights already ranks the largest shared infrastructure groups.
	// Only the Correlation tab needs to load the full graph.
	let ordered = $derived.by(() => {
		const results = [...cards];
		if (visible && scan.subdomains_found >= 2 && insights) {
			const groups = insights.clusters;
			const top = groups
				.filter((g, i) => groups.findIndex((other) => other.kind === g.kind) === i)
				.slice(0, 3);
			results.push({
				tab: CORRELATION_TAB,
				label: 'Correlation',
				count: groups[0]?.count ?? 0,
				unit: 'hosts in largest group',
				facts: top.map((g) => [g.reason, g.count])
			});
		}
		return results.sort((a, b) => order.indexOf(a.label) - order.indexOf(b.label));
	});
</script>

<section bind:this={container} class="grid gap-3" aria-label="Other scan results">
	<h2 class="text-lg font-semibold tracking-tight">Software, data and related assets</h2>
	<div
		class="grid items-stretch gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr))]"
	>
		{#if appApplicable && (apps || !loading)}
			<Card.Root data-widget="Mobile apps" class="min-w-0 gap-0 overflow-hidden py-0">
				{#if apps}
					<div class="border-b px-4 py-2 text-xs text-muted-foreground">
						Latest target inventory · {formatDateTime(apps.checked_at)}
					</div>
					<MobileAppsCell targetId={scan.target_id} report={apps} class="grow" />
				{:else}
					<a href={appUrl} class="group flex flex-1 flex-col gap-3 p-4 text-sm"
						><span class="flex items-center gap-2 font-semibold"
							><Smartphone class="size-4" />Mobile apps <ArrowUpRight
								class="ml-auto size-4 group-hover:text-primary"
							/></span
						>
						<span class="text-muted-foreground"
							>{missing.includes('Mobile apps')
								? 'Target inventory could not be loaded.'
								: 'No mobile app inventory is available for this target yet.'}</span
						>
						<span class="mt-auto text-xs text-primary">View target</span></a
					>
				{/if}
			</Card.Root>
			{#if changes.length || comparison?.mobile_apps}
				<Card.Root class="min-w-0 gap-2 overflow-hidden py-0">
					<h3 class="px-4 pt-4 text-sm font-semibold">Mobile app changes</h3>
					{#if comparison?.mobile_apps}
						<p class="px-4 text-xs text-muted-foreground">Between the compared scans</p>
						<div class="-mx-2">
							<MobileAppsStrip targetId={scan.target_id} apps={comparison.mobile_apps} />
						</div>
					{/if}
					{#if changes.length}
						<p class="px-4 text-xs text-muted-foreground">Recorded by this scan</p>
						{#each changes as change (change.id)}
							{#each [...change.added, ...change.removed].slice(0, 3) as app (app.platform + '|' + app.identifier)}
								<a
									href={appUrl}
									class="flex min-w-0 items-center gap-2 px-4 pb-2 text-xs hover:text-primary"
								>
									<PlatformIcon platform={app.platform} /><span class="grow truncate font-mono"
										>{app.app_id}</span
									>
									<span class={change.added.includes(app) ? 'text-info' : 'text-muted-foreground'}
										>{change.added.includes(app) ? 'Added' : 'Removed'}</span
									>
								</a>
							{/each}
						{/each}
					{/if}
					<a href={appUrl} class="mt-auto px-4 pb-3 text-xs text-primary">View app history</a>
				</Card.Root>
			{/if}
		{/if}
		{#if scan.subdomains_found ? reach.some((r) => r.value != null) : httpServices}
			<Card.Root class="min-w-0 gap-2 p-4">
				<h3 class="text-sm font-semibold">Web reachability</h3>
				{#if scan.subdomains_found}
					<p class="text-xs text-muted-foreground">
						Of {plural(scan.subdomains_found, 'web asset')}
					</p>
					{#each reach as row (row.label)}
						{#if row.value != null}
							<button
								class="group grid gap-2 border-t pt-2 text-left text-xs hover:text-primary"
								onclick={() => onTab('web-assets', row.query)}
							>
								<span class="flex items-center gap-2"
									>{row.label}<span class="ml-auto tabular-nums">{formatCount(row.value)}</span
									><ChevronRight class="size-3.5" /></span
								>
								<span class="h-1 rounded-full bg-muted"
									><span
										class="block h-1 rounded-full bg-primary/70"
										style:width={Math.min(100, (row.value / scan.subdomains_found) * 100) + '%'}
									></span></span
								>
							</button>
						{/if}
					{/each}
				{:else if httpServices}
					<button
						class="flex items-center justify-between py-3 text-sm hover:text-primary"
						onclick={() => onTab('services', 'is:http')}
						>{plural(httpServices, 'HTTP service')}<ChevronRight class="size-4" /></button
					>
				{/if}
			</Card.Root>
		{/if}
		{#if deadlines.some((d) => d.value)}
			<Card.Root class="min-w-0 gap-2 p-4">
				<h3 class="text-sm font-semibold">Certificate deadlines</h3>
				<p class="text-xs text-muted-foreground">TLS certificates observed on this scan</p>
				{#each deadlines as d (d.label)}
					<button
						class="flex items-center gap-2 border-t py-2 text-left text-xs enabled:hover:text-primary"
						disabled={!d.value}
						onclick={() => onTab('web-assets', d.query)}
					>
						<span
							class="size-2 rounded-full {!d.value
								? 'bg-muted-foreground'
								: d.label === 'Expired'
									? 'bg-sev-critical-ink'
									: 'bg-warning'}"
						></span>{d.label}<span class="ml-auto tabular-nums">{formatCount(d.value)}</span
						><ChevronRight class="size-3.5" />
					</button>
				{/each}
			</Card.Root>
		{/if}
		{#each ordered as tile (tile.label)}
			{@const spec = SCAN_TAB_DEFS.find((t) => t.key === tile.tab)}
			<button
				data-widget={tile.label}
				class="group flex min-w-0 flex-col gap-2 rounded-xl border bg-card p-4 text-left hover:border-primary/50"
				onclick={() => onTab(tile.tab)}
			>
				<span class="flex w-full items-center gap-2 text-sm font-semibold">
					{#if tile.label === 'AI services'}<Bot
							class="size-4 text-muted-foreground"
						/>{:else if spec}<spec.icon class="size-4 text-muted-foreground" />{/if}
					{tile.label}<ArrowUpRight
						class="ml-auto size-4 text-muted-foreground group-hover:text-primary"
					/></span
				>
				<span class="text-xs text-muted-foreground"
					><strong class="mr-1 text-2xl font-semibold tracking-tight text-foreground tabular-nums"
						>{formatCount(tile.count)}</strong
					>
					{tile.unit}</span
				>
				{#each tile.facts as [label, n], i (i)}
					<span class="flex w-full items-center justify-between gap-3 border-t pt-2 text-xs"
						><span class="truncate text-muted-foreground">{label}</span><span
							class="max-w-1/2 truncate font-medium tabular-nums"
							>{typeof n === 'number' ? formatCount(n) : n}</span
						></span
					>
				{:else}<span class="text-xs text-muted-foreground"
						>{tile.tab === NOTES_TAB ? 'Open notes to add context' : 'No shared groups'}</span
					>{/each}
			</button>
		{/each}
		{#if loading}<Skeleton class="h-44 w-full rounded-xl" />{/if}
	</div>
	{#if missing.length && !loading}<div
			class="flex flex-wrap items-center gap-2 text-xs text-muted-foreground"
		>
			Unavailable · {missing.join(', ')}<Button
				size="sm"
				variant="outline"
				onclick={() => revision++}>Retry</Button
			>
		</div>{/if}
</section>
