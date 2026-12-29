<script lang="ts">
	import Stat from '$lib/components/stat.svelte';
	import { formatCount } from '$lib/utilities/numbers';
	import { untrack } from 'svelte';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import * as Sheet from '$lib/components/ui/sheet';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Switch } from '$lib/components/ui/switch';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import OutcomeMark, { type Outcome as Mark } from '$lib/components/outcome-mark.svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import SeverityMark from '$lib/components/scans/results/vulnerabilities/severity-mark.svelte';
	import Zap from '@lucide/svelte/icons/zap';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { tripwiresApi } from '$lib/api/tripwires';
	import { ROUTES } from '$lib/config/routes';
	import {
		CHECK_STATUS_VARIANT,
		FIRE_ON_VERB,
		RECENT_DAYS,
		CheckStatus,
		checkStatusLabel,
		dimensionSpec,
		FireOn,
		fireOnLabel,
		isDaily,
		OutcomeStatus,
		sourcePage,
		triggerLabel
	} from '$lib/config/tripwires';
	import { tripwiresStore } from '$lib/stores/tripwires.svelte';
	import type { Outcome, Tripwire, TripwireRun, TripwireRunCounts } from '$lib/types/tripwire';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { scopeText } from './format';
	import QueryChip from './query-chip.svelte';

	interface Props {
		tripwire: Tripwire | null;
		projectId: string;
		focusRunId?: string | null;
		onOpenChange: (open: boolean) => void;
		onEdit: (tripwire: Tripwire) => void;
		onToggle: (tripwire: Tripwire, enabled: boolean) => void;
	}

	let { tripwire, projectId, focusRunId = null, onOpenChange, onEdit, onToggle }: Props = $props();

	const PAGE_SIZE = 20;
	const TABS = [
		{ key: CheckStatus.Fired, label: checkStatusLabel(CheckStatus.Fired) },
		{ key: CheckStatus.Quiet, label: checkStatusLabel(CheckStatus.Quiet) },
		{ key: 'all', label: 'All' }
	];

	let tab = $state<string>(CheckStatus.Fired);
	let page = $state(1);
	let runs = $state<TripwireRun[]>([]);
	let total = $state(0);
	let counts = $state<TripwireRunCounts | null>(null);
	let loading = $state(false);
	let failed = $state(false);
	let expanded = $state<string | null>(null);
	let loadedFor = $state<string | null>(null);
	let pinned = $state<TripwireRun | null>(null);
	let seq = 0;

	let spec = $derived(tripwire ? dimensionSpec(tripwire.dimension) : null);
	let daily = $derived(tripwire ? isDaily(tripwire.trigger) : false);
	let source = $derived(tripwire ? tripwiresStore.source(tripwire.source) : null);
	let sourceLine = $derived(
		tripwire && daily
			? [
					source?.label ?? tripwire.source ?? '',
					...tripwiresStore.paramLabels(tripwire.source, tripwire.params)
				].join(' · ')
			: ''
	);
	let verb = $derived(tripwire ? (FIRE_ON_VERB[tripwire.fire_on as FireOn] ?? 'fired') : 'fired');
	let tabCounts = $derived(
		counts
			? { [CheckStatus.Fired]: counts.fired, [CheckStatus.Quiet]: counts.quiet, all: counts.total }
			: null
	);
	let shown = $derived.by(() => {
		const focus = pinned;
		if (!focus || page !== 1 || (tab !== 'all' && tab !== focus.status)) return runs;
		return runs.some((r) => r.id === focus.id) ? runs : [focus, ...runs];
	});

	$effect(() => {
		const row = tripwire;
		if (!row) {
			loadedFor = null;
			return;
		}
		if (loadedFor === row.id) return;
		untrack(() => {
			loadedFor = row.id;
			tab = CheckStatus.Fired;
			page = 1;
			expanded = focusRunId;
			pinned = null;
			const focus = focusRunId;
			void loadCounts(row.id);
			void load(row.id).then(() => {
				if (focus && loadedFor === row.id && !runs.some((r) => r.id === focus)) {
					void loadFocus(row.id, focus);
				}
			});
		});
	});

	async function loadFocus(id: string, runId: string) {
		try {
			const run = await tripwiresApi.run(runId, projectId);
			if (loadedFor === id && run.tripwire_id === id) pinned = run;
		} catch {
			pinned = null;
		}
	}

	async function loadCounts(id: string) {
		try {
			counts = await tripwiresApi.runCounts(id, projectId);
		} catch {
			counts = null;
		}
	}

	async function load(id: string) {
		const mine = ++seq;
		loading = true;
		failed = false;
		try {
			const res = await tripwiresApi.runs(id, projectId, {
				status: tab === 'all' ? null : tab,
				page,
				size: PAGE_SIZE
			});
			if (mine !== seq) return;
			runs = res.items;
			total = res.total;
		} catch {
			if (mine !== seq) return;
			runs = [];
			total = 0;
			failed = true;
		} finally {
			if (mine === seq) loading = false;
		}
	}

	function setTab(key: string) {
		tab = key;
		page = 1;
		if (tripwire) void load(tripwire.id);
	}

	function setPage(next: number) {
		page = next;
		if (tripwire) void load(tripwire.id);
	}

	function outcomeMark(o: Outcome): Mark {
		if (o.status === OutcomeStatus.Done) return 'done';
		if (o.status === OutcomeStatus.Failed) return 'failed';
		return 'hollow';
	}

	function resultsHref(run: TripwireRun): string {
		if (!tripwire || !spec) return '';
		const query =
			tripwire.fire_on === FireOn.Appears
				? `${tripwire.query.trim() ? `(${tripwire.query.trim()}) ` : ''}is:new`
				: tripwire.query;
		if (!run.scan_id) return '';
		return ROUTES.results(spec.tab, run.scan_id, query ? { [spec.queryParam]: query } : undefined);
	}

	function resultsLabel(run: TripwireRun): string {
		if (!tripwire || !spec) return '';
		const appears = tripwire.fire_on === FireOn.Appears;
		const n = appears ? run.fired : run.matched;
		const noun = n === 1 ? spec.noun : spec.nounPlural;
		return appears
			? `Open ${formatCount(n)} ${noun} that appeared`
			: `Open ${formatCount(n)} matching ${noun}`;
	}
</script>

<Sheet.Root open={tripwire !== null} {onOpenChange}>
	<Sheet.Content size="lg" side="right" class="flex flex-col gap-0 p-0">
		{#if tripwire && spec}
			<Sheet.Header class="gap-2 border-b px-5 py-4">
				<div class="flex items-center gap-3 pr-8">
					<Sheet.Title class="min-w-0 flex-1 truncate">{tripwire.name}</Sheet.Title>
					<Switch
						checked={tripwire.enabled}
						onCheckedChange={(v) => onToggle(tripwire, v)}
						aria-label={tripwire.enabled ? 'Pause tripwire' : 'Resume tripwire'}
					/>
					<Button variant="outline" size="sm" onclick={() => onEdit(tripwire)}>Edit</Button>
				</div>
				<Sheet.Description class="flex flex-wrap items-center gap-x-2 gap-y-1">
					{#if daily}
						<span
							>{sourceLine} · {scopeText(tripwire.scope, tripwire.scope.labels)} ·
							{triggerLabel(tripwire.trigger)}</span
						>
					{:else}
						<span>{spec.label}</span>
						<QueryChip dimension={tripwire.dimension} query={tripwire.query} />
						<span
							>· {fireOnLabel(tripwire.fire_on)} · {scopeText(
								tripwire.scope,
								tripwire.scope.labels
							)} ·
							{triggerLabel(tripwire.trigger)}</span
						>
					{/if}
				</Sheet.Description>
			</Sheet.Header>

			<div class="grid grid-cols-3 divide-x border-b">
				<Stat
					size="sm"
					class="px-5 py-3"
					label="Triggers in the last {RECENT_DAYS} days"
					value={tripwire.recent_fired}
				/>
				<Stat size="sm" class="px-5 py-3" label="Total triggers" value={tripwire.fired_count} />
				<Stat
					size="sm"
					class="px-5 py-3"
					label={daily ? 'Changes checked' : 'Runs checked'}
					value={counts?.total ?? 0}
				/>
			</div>

			<div class="border-b px-2">
				<CountTabs tabs={TABS} value={tab} counts={tabCounts} onChange={setTab} />
			</div>

			<ScrollArea class="min-h-0 flex-1">
				{#if loading && shown.length === 0}
					<RowSkeleton rows={5} padding="px-5" />
				{:else if failed && shown.length === 0}
					<EmptyState bare icon={TriangleAlert} title="Checks not loaded">
						<Button size="sm" variant="outline" onclick={() => void load(tripwire.id)}>
							Retry
						</Button>
					</EmptyState>
				{:else if shown.length === 0}
					<EmptyState
						bare
						icon={Zap}
						title={tab === CheckStatus.Fired ? 'No triggers' : 'No checks'}
					/>
				{:else}
					<div class="flex flex-col divide-y divide-border/60">
						{#each shown as run (run.id)}
							{@const open = expanded === run.id}
							{@const fired = run.status === CheckStatus.Fired}
							<div class={focusRunId === run.id ? 'bg-primary/5' : ''}>
								<button
									type="button"
									class="grid w-full grid-cols-[84px_minmax(0,1fr)_auto_auto] items-start gap-3 px-5 py-3 text-left transition-colors hover:bg-muted/40"
									aria-expanded={open}
									onclick={() => (expanded = open ? null : run.id)}
								>
									<span class="flex flex-col gap-0.5">
										<span class="text-sm font-medium">{relativeTime(run.checked_at)}</span>
										<span class="text-2xs text-muted-foreground"
											>{formatDateTime(run.fired_at ?? run.checked_at)}</span
										>
									</span>
									<span class="flex min-w-0 flex-col gap-0.5">
										<span class="font-mono text-sm wrap-anywhere">{run.target_value}</span>
										<span class="text-xs text-muted-foreground">
											{#if fired && daily}
												{formatCount(run.fired)}
												{run.fired === 1
													? (source?.noun ?? 'change')
													: (source?.noun_plural ?? 'changes')}
											{:else if fired}
												{formatCount(run.fired)}
												{run.fired === 1 ? spec.noun : spec.nounPlural}
												{verb} · {formatCount(run.matched)} matching
											{:else if run.detail}
												{run.detail}
											{:else}
												{formatCount(run.matched)} matching
											{/if}
										</span>
									</span>
									<Badge
										variant={CHECK_STATUS_VARIANT[run.status as CheckStatus] ?? 'outline'}
										class="mt-0.5"
									>
										{checkStatusLabel(run.status)}
									</Badge>
									<ChevronDown
										class="mt-1 size-4 text-muted-foreground transition-transform {open
											? 'rotate-180'
											: ''}"
									/>
								</button>
								{#if open}
									<div class="flex flex-col gap-3 pr-5 pb-3 pl-29">
										{#if run.rows.length > 0}
											<div class="flex flex-col divide-y divide-border/60 rounded-md border">
												{#each run.rows.slice(0, 50) as row (row.key)}
													<div class="flex items-start justify-between gap-3 px-2.5 py-1.5 text-xs">
														<span class="min-w-0 flex-1 font-mono wrap-anywhere">{row.label}</span>
														{#if row.severity}
															<SeverityMark severity={row.severity} />
														{:else if daily}
															<span class="text-muted-foreground">{row.detail}</span>
														{:else}
															<span
																class="max-w-[50%] text-right wrap-anywhere text-muted-foreground"
																>{row.detail}</span
															>
														{/if}
													</div>
												{/each}
											</div>
											{#if run.fired > run.rows.length}
												<span class="text-2xs text-muted-foreground"
													>{run.rows.length} of {formatCount(run.fired)} shown</span
												>
											{/if}
										{/if}
										{#if run.outcomes.length > 0}
											<div class="flex flex-col gap-1.5">
												{#each run.outcomes as outcome, i (i)}
													<div class="flex items-start gap-2 text-xs">
														<OutcomeMark outcome={outcomeMark(outcome)} />
														<span
															class="min-w-0 leading-5 wrap-anywhere {outcome.status ===
															OutcomeStatus.Failed
																? 'text-destructive'
																: ''}">{outcome.detail}</span
														>
														{#if outcome.scan_id}
															<a
																href={ROUTES.scan(outcome.scan_id)}
																class="hit-24 ml-auto flex h-5 shrink-0 items-center text-muted-foreground hover:text-primary"
																aria-label="Open run"
															>
																<ArrowUpRight class="size-3.5" />
															</a>
														{/if}
													</div>
												{/each}
											</div>
										{/if}
										<div class="flex items-center gap-2">
											{#if run.scan_id}
												<Button variant="outline" size="sm" href={resultsHref(run)}
													>{resultsLabel(run)}</Button
												>
												<Button variant="ghost" size="sm" href={ROUTES.scan(run.scan_id)}
													>Open scan</Button
												>
											{:else}
												{@const page = sourcePage(tripwire.source)}
												<Button
													variant="outline"
													size="sm"
													href={ROUTES.target(run.target_id, page?.tab)}
													>{page?.label ?? 'Open target'}</Button
												>
											{/if}
										</div>
									</div>
								{/if}
							</div>
						{/each}
					</div>
				{/if}
			</ScrollArea>
			{#if total > PAGE_SIZE}
				<ResultsPagination
					{total}
					page={page - 1}
					pageSize={PAGE_SIZE}
					noun="check"
					plural="checks"
					onPage={(next) => setPage(next + 1)}
				/>
			{/if}
		{/if}
	</Sheet.Content>
</Sheet.Root>
