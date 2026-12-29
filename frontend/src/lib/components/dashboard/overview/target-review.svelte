<script lang="ts">
	import { returnFocus } from './focus';
	import { freshness } from '$lib/utilities/dashboard-summary';
	import { tick } from 'svelte';
	import { toast } from 'svelte-sonner';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Copy from '@lucide/svelte/icons/copy';
	import Focus from '@lucide/svelte/icons/focus';
	import Search from '@lucide/svelte/icons/search';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import * as Dialog from '$lib/components/ui/dialog';
	import { ROUTES } from '$lib/config/routes';
	import { STALE_DAYS } from '$lib/config/dashboard';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { SEVERITY_ORDER, severityLabel } from '$lib/config/vulnerabilities';
	import type { DashboardOverview } from '$lib/types/dashboard';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { quoteValue } from '$lib/utilities/query-lexer';
	import { scopeClause, useScopedRoutes } from '../scope-links';
	import { reviewTargets, type ReviewFilter } from './target-view';
	import { tones, type targetRows } from './report';

	let {
		rows,
		overview,
		onFocus,
		loading
	}: {
		rows: ReturnType<typeof targetRows>;
		overview: DashboardOverview;
		onFocus: (id: string) => void;
		loading: boolean;
	} = $props();
	const routes = useScopedRoutes();
	const filters = [
		{ key: 'all', label: 'All' },
		{ key: 'critical', label: 'Critical' },
		{ key: 'gaps', label: 'Coverage gaps' },
		{ key: 'unscheduled', label: 'Unscheduled' }
	] as const;
	let open = $state(false);
	let filter = $state<ReviewFilter>('all');
	let query = $state('');
	let picked = $state<string | null>(null);
	let list = $state<HTMLElement | null>(null);
	let heading = $state<HTMLHeadingElement>();
	let detail = $state(false);
	const groups = $derived(reviewTargets(rows, overview.generated_at));
	const matches = $derived(
		groups[filter].filter((t) => t.value.toLowerCase().includes(query.trim().toLowerCase()))
	);
	const current = $derived(matches.find((t) => t.id === picked) ?? matches[0]);
	const highlights = $derived(
		overview.risk.queue.filter((f) => f.target_id === current?.id).slice(0, 3)
	);
	const clause = $derived(current ? scopeClause([current.value]) : '');
	const findings = (severity?: string) =>
		routes.rows(Dim.VULNERABILITIES, clause + (severity ? ' and severity:' + severity : ''));
	const hasCounts = $derived(rows.some((t) => t.findings !== null));
	const unavailable = $derived(loading ? 'Loading…' : 'Unavailable');

	let restoreFocus: ReturnType<typeof returnFocus> | undefined;
	export function capture() {
		return open ? { filter, query, picked, detail } : null;
	}
	export function resume(state: NonNullable<ReturnType<typeof capture>>) {
		show(state.picked, state.filter);
		query = state.query;
		detail = state.detail;
	}
	export function show(id: string | null = null, group: ReviewFilter = 'all') {
		restoreFocus = returnFocus();
		query = '';
		filter = group;
		picked = id;
		detail = !!id;
		open = true;
	}
	async function choose(id: string) {
		picked = id;
		detail = true;
		await tick();
		heading?.focus({ preventScroll: true });
	}
	async function backToList() {
		detail = false;
		await tick();
		const active = list?.querySelector<HTMLButtonElement>('[aria-pressed=true]');
		active?.focus({ preventScroll: true });
		active?.scrollIntoView({ block: 'nearest' });
	}
	function navigate(event: KeyboardEvent) {
		if (
			event.target instanceof HTMLInputElement ||
			event.ctrlKey ||
			event.shiftKey ||
			event.altKey ||
			event.metaKey
		)
			return;
		if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
		if (!current || !list?.contains(event.target as Node)) return;
		event.preventDefault();
		const next = matches[matches.indexOf(current) + (event.key === 'ArrowDown' ? 1 : -1)];
		if (!next) return;
		picked = next.id;
		void backToList();
	}
	function reset(group: ReviewFilter) {
		filter = group;
		detail = false;
		picked = null;
		query = '';
		list?.scrollTo(0, 0);
	}
	async function copy() {
		if (!current) return;
		const lines = [
			current.value + ' · ' + formatDateTime(overview.generated_at),
			'Open findings ' + (current.findings ?? 'unavailable'),
			...SEVERITY_ORDER.filter((s) => current.counts[s]).map(
				(s) => severityLabel(s) + ' ' + current.counts[s]
			),
			'Web assets ' + (current.assets ?? 'unavailable'),
			current.last_at
				? 'Last assessment ' + formatDateTime(current.last_at) + ' · ' + current.last_status
				: 'No assessments',
			current.monitored ? 'Scheduled' : 'Unscheduled'
		];
		if (await writeClipboard(lines.join('\n'))) toast.success('Target summary copied');
		else toast.error('Could not copy target summary');
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content
		size="xl"
		class="asm inspectDialog targetReview"
		onkeydown={navigate}
		onCloseAutoFocus={(e) => restoreFocus?.(e)}
		onOpenAutoFocus={async (e) => {
			e.preventDefault();
			await tick();
			if (picked) {
				list?.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest' });
				heading?.focus({ preventScroll: true });
			} else list?.querySelector('button')?.focus({ preventScroll: true });
		}}
	>
		<div class="inspectHead">
			<Dialog.Title>Review targets</Dialog.Title>
			<Dialog.Description class="sub"
				>{plural(rows.length, 'target')} in scope · {filter === 'gaps'
					? 'Latest assessment incomplete or older than ' + STALE_DAYS + ' days, or never assessed'
					: 'Sorted by critical findings, then total open findings'}</Dialog.Description
			>
		</div>
		<div class="reviewSplit" class:showDetail={detail && current}>
			<div class="reviewList">
				<div class="reviewFilters">
					<label class="row"
						><Search class="i sm" /><Input
							class="h-auto border-0 bg-transparent p-0 shadow-none focus-visible:ring-0 dark:bg-transparent"
							type="search"
							aria-label="Search in target review"
							placeholder="Find a target"
							bind:value={query}
							oninput={() => {
								picked = null;
								list?.scrollTo(0, 0);
							}}
						/></label
					>
					<ToggleGroup.Root
						class="wrap w-full"
						aria-label="Target filter"
						type="single"
						size="sm"
						spacing={1}
						value={filter}
						onValueChange={(value) => {
							const item = filters.find((f) => f.key === value);
							if (item) reset(item.key);
						}}
					>
						{#each filters as item (item.key)}
							<ToggleGroup.Item class="h-auto min-w-0" value={item.key}
								>{item.label}
								<span
									>{item.key === 'critical' && !hasCounts
										? loading
											? '…'
											: 'N/A'
										: groups[item.key].length}</span
								></ToggleGroup.Item
							>
						{/each}
					</ToggleGroup.Root>
				</div>
				<ScrollArea class="reviewScroll" bind:viewportRef={list}>
					{#each matches as t (t.id)}
						<button
							class="reviewItem"
							aria-pressed={current?.id === t.id}
							onclick={() => choose(t.id)}
						>
							<span class="mono">{t.value}</span>
							<span class="sub"
								>{#if filter === 'gaps'}{t.last_at
										? t.last_status + ' · ' + relativeTime(t.last_at)
										: 'Never assessed'}{:else if t.findings === null}{unavailable}{:else}{#if t.counts.critical}<strong
											class="crit">{t.counts.critical} critical</strong
										> ·
									{/if}{t.findings} open{/if}</span
							>
							<ChevronRight class="i sm" />
						</button>
					{:else}
						<div class="empty">
							{filter === 'critical' && !hasCounts
								? loading
									? 'Loading critical counts…'
									: 'Critical counts unavailable'
								: 'No matching targets'}<Button
								variant="link"
								size="sm"
								class="link"
								onclick={() => reset('all')}>Show all targets</Button
							>
						</div>
					{/each}
				</ScrollArea>
			</div>
			{#if current}
				{@const t = current}{@const state = freshness(t, Date.parse(overview.generated_at))}
				<div class="reviewDetail">
					<Button variant="link" size="sm" class="link reviewBack" onclick={backToList}
						><ArrowLeft class="i sm" />Target list</Button
					>
					{#key t.id}
						<ScrollArea class="reviewScroll">
							<h3 bind:this={heading} tabindex="-1">{t.value}</h3>
							<div class="between wrap">
								<span class="sub"
									>{t.last_at
										? 'Last assessment · ' + relativeTime(t.last_at) + ' · ' + t.last_status
										: 'Never assessed'}</span
								>
								<span class={t.monitored ? 'mint small' : 'hi small'}
									>{t.monitored ? 'Scheduled' : 'Unscheduled'}</span
								>
							</div>

							{#if state !== 'completed'}<p class="text-sm text-warning">
									{state === 'stale'
										? 'Last assessment is older than ' + STALE_DAYS + ' days.'
										: state === 'never'
											? 'No assessment has established coverage.'
											: 'The latest assessment is incomplete.'} Coverage is unconfirmed.
								</p>{/if}
							<div class="reviewNumbers">
								<a href={findings()}
									><span>Open findings <ChevronRight class="i sm" /></span><b
										>{t.findings ?? unavailable}</b
									></a
								>
								<a href={routes.rows(Dim.WEB_ASSETS, clause)}
									><span>Web assets <ChevronRight class="i sm" /></span><b
										>{t.assets ?? unavailable}</b
									></a
								>
							</div>
							{#if t.findings}
								<div class="reviewLevels">
									{#each SEVERITY_ORDER.filter((s) => t.counts[s]) as severity (severity)}
										<a href={findings(severity)}
											><span>{severityLabel(severity)}</span>
											<span class="reviewTrack"
												><i
													style:width={(100 * t.counts[severity]) / (t.findings || 1) + '%'}
													style:background={tones[severity]}
												></i></span
											>
											<b>{t.counts[severity]}</b><ChevronRight class="i sm" />
										</a>
									{/each}
								</div>
							{/if}
							{#if highlights.length}
								<h4>From the review queue</h4>
								{#each highlights as f (f.id)}
									<a
										class="reviewFinding"
										href={ROUTES.scanTab(f.scan_id, 'vulnerabilities', {
											vuln_q: 'template=' + quoteValue(f.template_id),
											vuln_view: 'findings'
										})}
									>
										<i class="dot" style:color={tones[f.severity]}></i><span>{f.name}</span
										><ChevronRight class="i sm" />
									</a>
								{/each}
							{/if}
							<div class="row wrap reviewLinks">
								<Button variant="link" size="sm" class="link" href={ROUTES.scansForTarget(t.id)}
									>Assessment history <ArrowRight class="i sm" /></Button
								>
								<Button variant="link" size="sm" class="link" href={ROUTES.target(t.id)}
									>Target details <ArrowRight class="i sm" /></Button
								>
							</div>
						</ScrollArea>
					{/key}
					<div class="inspectFoot between wrap">
						<Button variant="link" size="sm" class="link" onclick={copy}
							><Copy class="i sm" />Copy summary</Button
						>
						<Button
							variant="default"
							class="btn primary"
							onclick={() => {
								open = false;
								onFocus(t.id);
							}}><Focus class="i sm" />Focus dashboard</Button
						>
					</div>
				</div>
			{:else}<div class="reviewDetail empty">Select a target to review</div>{/if}
		</div>
	</Dialog.Content>
</Dialog.Root>
