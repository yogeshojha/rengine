<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import CircleSlash from '@lucide/svelte/icons/circle-slash';
	import Info from '@lucide/svelte/icons/info';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Popover from '$lib/components/ui/popover';
	import { Button } from '$lib/components/ui/button';
	import { SvelteMap } from 'svelte/reactivity';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { COVERAGE_STATUS_LABELS, CoverageStatus } from '$lib/config/vulnerabilities';
	import { TIER_HELP, TIER_LABELS, TIER_ORDER } from '$lib/config/scan-surface';
	import type { CoverageRead, ScanVulnerabilities } from '$lib/utilities/vulns';

	interface Props {
		vulns: ScanVulnerabilities;
		compact?: boolean;
		projectWide?: boolean;
	}

	let { vulns, compact = false, projectWide = false }: Props = $props();

	let coverage = $derived(vulns.coverage);

	interface TierRow {
		key: string;
		label: string;
		help: string | null;
		status: string;
		batches: number;
		checks: number | null;
		targets: number;
		covered: number;
		requests: number | null;
		errors: number | null;
		dropped: number;
		filtered: number;
		unloaded: number;
		error: string | null;
		sample: string | null;
	}

	const n = (value: number | null | undefined) =>
		value === null || value === undefined ? null : formatCount(value);

	const sum = (values: (number | null)[]): number | null => {
		const known = values.filter((v): v is number => v !== null);
		return known.length ? known.reduce((a, b) => a + b, 0) : null;
	};

	const worst = (statuses: string[]): string => {
		if (statuses.every((s) => s === CoverageStatus.SKIPPED)) return CoverageStatus.SKIPPED;
		if (statuses.some((s) => s === CoverageStatus.FAILED)) return CoverageStatus.FAILED;
		if (statuses.some((s) => s === CoverageStatus.PARTIAL || s === CoverageStatus.SKIPPED))
			return CoverageStatus.PARTIAL;
		return CoverageStatus.COMPLETED;
	};

	let ran = $derived(coverage.some((c) => c.status !== CoverageStatus.SKIPPED));
	let tiers = $derived.by((): TierRow[] => {
		const groups = new SvelteMap<string, CoverageRead[]>();
		for (const row of coverage) {
			const key = row.tier ?? row.group;
			groups.set(key, [...(groups.get(key) ?? []), row]);
		}
		const order = (key: string) => {
			const i = TIER_ORDER.indexOf(key);
			return i === -1 ? TIER_ORDER.length : i;
		};
		return [...groups.entries()]
			.sort((a, b) => order(a[0]) - order(b[0]))
			.map(([key, rows]) => {
				const dropped = rows.reduce((a, c) => a + c.hosts_dropped_count, 0);
				const unloaded = rows.reduce(
					(a, c) =>
						a +
						(c.templates_selected != null && c.templates_loaded != null
							? Math.max(0, c.templates_selected - c.templates_loaded)
							: 0),
					0
				);
				const selected = rows
					.map((r) => r.templates_selected)
					.filter((v): v is number => v != null);
				return {
					key,
					label: TIER_LABELS[key] ?? key,
					help: TIER_HELP[key] ?? null,
					status: worst(rows.map((r) => r.status)),
					batches: rows.length,
					checks: selected.length ? Math.max(...selected) : null,
					targets: rows.reduce((a, c) => a + c.hosts_total, 0),
					covered: rows.reduce((a, c) => a + c.hosts_covered, 0),
					requests: sum(rows.map((r) => r.requests_sent)),
					errors: sum(rows.map((r) => r.errors)),
					dropped,
					filtered: rows.reduce((a, c) => a + (c.echo_filtered ?? 0), 0),
					unloaded,
					error: rows.find((r) => r.error)?.error ?? null,
					sample: rows.find((r) => r.hosts_dropped.length)?.hosts_dropped[0]?.host ?? null
				};
			});
	});
	let checks = $derived(vulns.templates_run ?? 0);
	let targets = $derived(vulns.scanned_hosts);
	let covered = $derived(vulns.surface?.covered ?? 0);
	let requests = $derived(vulns.requests_sent);
	let errors = $derived(sum(coverage.map((c) => c.errors)));
	let dropped = $derived(vulns.targets_dropped);
	let filtered = $derived(coverage.reduce((a, c) => a + (c.echo_filtered ?? 0), 0));
	let partial = $derived(ran && coverage.some((c) => c.status !== CoverageStatus.COMPLETED));
	let Icon = $derived(!ran ? CircleSlash : partial ? TriangleAlert : CircleCheck);
	let tone = $derived(
		!ran ? 'text-muted-foreground' : partial ? 'text-warning' : 'text-muted-foreground'
	);
	let summary = $derived.by(() => {
		if (!ran) return vulns.total ? 'No scanner coverage recorded' : 'Not scanned';
		const parts = [
			`${n(checks)} ${checks === 1 ? 'check' : 'checks'}`,
			`${n(targets)} ${targets === 1 ? 'target' : 'targets'}`
		];
		if (covered) parts.push(`${n(covered)} covered by an equivalent web asset`);
		if (requests !== null) parts.push(`${n(requests)} ${requests === 1 ? 'request' : 'requests'}`);
		if (dropped) parts.push(`${n(dropped)} ${dropped === 1 ? 'target' : 'targets'} dropped`);
		else if (errors) parts.push(`${n(errors)} request ${errors === 1 ? 'error' : 'errors'}`);
		if (filtered)
			parts.push(`${n(filtered)} echoed ${filtered === 1 ? 'match' : 'matches'} filtered`);
		return parts.join(' · ');
	});
</script>

{#if ran || !projectWide}
	<div
		class="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs {tone} {compact
			? ''
			: 'border-b bg-muted/10 px-4 py-2'}"
	>
		<Icon class="size-3.5 shrink-0" />
		<span>{summary}</span>
		{#if coverage.length}
			<Popover.Root>
				<Popover.Trigger>
					{#snippet child({ props })}
						<Button
							{...props}
							variant="ghost"
							size="sm"
							class="h-6 px-1.5 text-xs font-normal text-muted-foreground hover:text-foreground"
						>
							<Info class="size-3" /> What ran
						</Button>
					{/snippet}
				</Popover.Trigger>
				<Popover.Content class="w-96 p-0" align="start">
					<div class="border-b px-3 py-2">
						<p class="text-sm font-medium">Scanner coverage</p>
						<p class="text-xs text-muted-foreground">
							A dash is a count the scanner did not report.
						</p>
					</div>
					<ScrollArea class="[&_[data-slot=scroll-area-viewport]]:max-h-96">
						<div class="divide-y">
							{#each tiers as row (row.key)}
								<div class="space-y-2 px-3 py-2.5">
									<div class="flex items-baseline justify-between gap-2">
										<span class="text-xs font-medium">{row.label}</span>
										<span
											class="text-2xs tracking-wide uppercase {row.status ===
											CoverageStatus.COMPLETED
												? 'text-success'
												: row.status === CoverageStatus.SKIPPED
													? 'text-muted-foreground'
													: 'text-warning'}"
										>
											{COVERAGE_STATUS_LABELS[row.status] ?? row.status}
										</span>
									</div>
									{#if row.help}
										<p class="text-2xs text-muted-foreground">{row.help}</p>
									{/if}
									<dl class="grid grid-cols-2 gap-x-4 gap-y-1 text-2xs">
										<div class="flex justify-between gap-2">
											<dt class="text-muted-foreground">Checks</dt>
											<dd class="font-mono tabular-nums">{n(row.checks) ?? '—'}</dd>
										</div>
										<div class="flex justify-between gap-2">
											<dt class="text-muted-foreground">Batches</dt>
											<dd class="font-mono tabular-nums">{n(row.batches)}</dd>
										</div>
										<div class="flex justify-between gap-2">
											<dt class="text-muted-foreground">Targets</dt>
											<dd class="font-mono tabular-nums">{n(row.targets)}</dd>
										</div>
										<div class="flex justify-between gap-2">
											<dt class="text-muted-foreground">Covered</dt>
											<dd class="font-mono tabular-nums">{n(row.covered)}</dd>
										</div>
										<div class="flex justify-between gap-2">
											<dt class="text-muted-foreground">Requests</dt>
											<dd class="font-mono tabular-nums">{n(row.requests) ?? '—'}</dd>
										</div>
										<div class="flex justify-between gap-2">
											<dt class="text-muted-foreground">Errors</dt>
											<dd class="font-mono tabular-nums">{n(row.errors) ?? '—'}</dd>
										</div>
									</dl>
									{#if row.unloaded}
										<p class="text-2xs text-warning">
											{n(row.unloaded)} selected {row.unloaded === 1 ? 'check' : 'checks'} did not load.
										</p>
									{/if}
									{#if row.dropped && row.sample}
										<p class="text-2xs text-warning">
											{n(row.dropped)}
											{row.dropped === 1 ? 'target' : 'targets'} dropped after repeated errors:
											<span class="font-mono">{row.sample}</span>
											{#if row.dropped > 1}and {n(row.dropped - 1)} more{/if}
										</p>
									{/if}
									{#if row.filtered}
										<p class="text-2xs text-muted-foreground">
											{n(row.filtered)} injection {row.filtered === 1 ? 'match' : 'matches'} filtered.
											The request URL was reflected into the response.
										</p>
									{/if}
									{#if row.error}
										<p class="text-2xs text-muted-foreground">{row.error}</p>
									{/if}
								</div>
							{/each}
						</div>
					</ScrollArea>
				</Popover.Content>
			</Popover.Root>
		{/if}
	</div>
{/if}
