<script lang="ts">
	import { dashboardStore } from '$lib/stores/dashboard.svelte';
	import { toast } from 'svelte-sonner';
	import { tick, type Snippet } from 'svelte';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Copy from '@lucide/svelte/icons/copy';
	import CellSkeleton from '$lib/components/skeleton/cell-skeleton.svelte';
	import * as Sheet from '$lib/components/ui/sheet';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Button } from '$lib/components/ui/button';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { ROUTES } from '$lib/config/routes';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import type { useQueue } from './queue.svelte';
	import { returnFocus } from './focus';
	import Hint from '$lib/components/hint.svelte';
	import { Scanner, severityLabel } from '$lib/config/vulnerabilities';
	import { evidenceLabel } from '$lib/config/evidence';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { relativeTime, formatDateTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { quoteValue } from '$lib/utilities/query-lexer';
	import type { DashboardFinding, DashboardRisk } from '$lib/types/dashboard';
	import Choices from './choices.svelte';
	import { useScopedRoutes } from '../scope-links';
	import { tones } from './report';

	let {
		risk,
		maximize,
		inspect,
		big = false,
		expand,
		queue
	}: {
		risk: DashboardRisk;
		maximize: () => void;
		inspect: (id: string) => void;
		big?: boolean;
		expand: Snippet;
		queue: ReturnType<typeof useQueue>;
	} = $props();
	const routes = useScopedRoutes();
	let selectedId = $state<DashboardFinding['id'] | null>(null);
	let viewport = $state<HTMLElement | null>(null);
	export function capture() {
		return selected ? { id: selected.id, top: viewport?.scrollTop ?? 0 } : null;
	}
	export async function resume(state: NonNullable<ReturnType<typeof capture>>) {
		if (!rows.some((f) => f.id === state.id)) {
			toast.info('This group is no longer in the selected queue.');
			return;
		}
		start(state.id);
		await tick();
		viewport?.scrollTo({ top: state.top });
	}

	let restoreFocus: ReturnType<typeof returnFocus> | undefined;
	function start(id: string) {
		restoreFocus = returnFocus();
		selectedId = id;
	}
	let rows = $derived(queue.rows);
	const reviewed = $derived(queue.tab === 'reviewed');
	const canEdit = $derived(may(Feature.TRIAGE));
	const statuses = [
		{ id: 'pending', label: 'Pending' },
		{ id: 'reviewed', label: 'Reviewed' }
	] as const;
	let position = $derived(rows.findIndex((f) => f.id === selectedId));
	let selected = $derived(rows[position]);
	function move(by: number) {
		if (rows[position + by]) selectedId = rows[position + by].id;
	}
	function navigate(event: KeyboardEvent) {
		if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey)
			return;
		if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
		event.stopPropagation();
		event.preventDefault();
		move(event.key === 'ArrowLeft' ? -1 : 1);
	}
	function idLabel(f: DashboardFinding) {
		if (f.scanner === Scanner.NUCLEI) return 'Template ID';
		if (f.scanner === Scanner.RENGINE) return 'Rule ID';
		return 'Template or rule ID';
	}
	async function copySummary(f: DashboardFinding) {
		const text = [
			severityLabel(f.severity) + ' · ' + f.name,
			f.target_value +
				' · ' +
				plural(f.finding_count, 'finding') +
				' on ' +
				plural(f.host_count, 'asset'),
			'Detected ' + formatDateTime(f.latest_at ?? f.discovered_at),
			'Evidence · ' + (evidenceLabel(f.evidence) || 'Observed'),
			idLabel(f) + ' · ' + f.template_id
		];
		if (await writeClipboard(text.join('\n'))) toast.success('Finding summary copied');
		else toast.error('Finding summary not copied');
	}
	async function toggle(f: DashboardFinding, advance = false) {
		if (advance && position === rows.length - 1 && queue.remaining) {
			await queue.more();
			if (selectedId !== f.id || queue.failed) return;
			if (queue.pageError) {
				toast.error('Next group not loaded.');
				return;
			}
		}
		const next = advance ? rows[position + 1]?.id : null;
		if ((await queue.toggle(f)) && selectedId === f.id) selectedId = next ?? null;
	}
</script>

<div class="cap between">
	<div>
		<h2><button onclick={maximize}>Review queue</button></h2>
		<span class="sub"
			>{queue.remaining
				? queue.total + ' of ' + risk.review_groups + ' groups'
				: plural(queue.total, 'group')} · {plural(risk.review_findings, 'priority finding')}</span
		>
	</div>
	<div class="row magtools wrap">
		{#if !queue.failed}<Choices
				label="Review status"
				value={queue.tab}
				onSelect={(v) => {
					if (v === 'pending' || v === 'reviewed') queue.tab = v;
				}}
				items={statuses}
			/>{/if}
		{@render expand()}
	</div>
</div>
{#if queue.failed}
	<div class="foot between" role="status">
		Review progress unavailable. Showing all loaded groups.<Button
			variant="link"
			onclick={() => queue.refresh()}
			disabled={queue.busy}>Retry</Button
		>
	</div>
{/if}
{#if queue.pageError}
	<div class="foot between" role="status">
		{#if queue.pageError === 'changed'}
			The queue changed.
			<Button
				variant="link"
				disabled={dashboardStore.loading}
				onclick={() => dashboardStore.refresh()}>Refresh dashboard</Button
			>
		{:else}
			Additional groups not loaded.
			<Button variant="link" disabled={queue.busy || queue.moreBusy} onclick={() => queue.refresh()}
				>Retry</Button
			>
		{/if}
	</div>
{/if}
{#if !queue.ready && !queue.failed}
	<div class="p-5"><CellSkeleton shape="list" /></div>
{:else if rows.length}
	<div class="qhead">
		<span>Severity</span><span>Finding / Target</span><span>Affected</span><span>Detected</span>
	</div>
	{#each rows.slice(0, big ? rows.length : 5) as f (f.id)}
		<Hint text={f.name}
			>{#snippet child(props)}<button {...props} class="qrow" onclick={() => start(f.id)}>
					<span class="badge" style:color={tones[f.severity]}
						><i class="dot"></i>{severityLabel(f.severity)}</span
					>
					<span class="reviewTitle"
						><strong>{f.name}</strong><span class="mono"
							>{f.target_value}{#if big}
								· {evidenceLabel(f.evidence) || 'Observed'}{/if}</span
						></span
					>
					<span class="mid">{plural(f.host_count, 'asset')}</span><time
						datetime={f.latest_at ?? f.discovered_at}
						>{relativeTime(f.latest_at ?? f.discovered_at)}</time
					><ChevronRight class="i sm" />
				</button>{/snippet}</Hint
		>
	{/each}
{:else if queue.remaining}
	{#if !queue.pageError}
		<div class="empty" role="status">
			{queue.moreBusy || queue.busy ? 'Checking remaining groups…' : 'More groups available.'}
		</div>
	{/if}
{:else if !queue.failed && !queue.pageError}
	<div class="empty">
		<strong>{reviewed ? 'No reviewed groups' : 'No pending groups'}</strong>
		{#if reviewed}
			<span class="sub">Review progress is separate from finding status.</span>
		{/if}
	</div>
{/if}
{#if queue.remaining && big && !queue.pageError && !queue.failed}
	<Button
		variant="link"
		class="link"
		disabled={queue.moreBusy || queue.busy}
		onclick={() => queue.more()}
		>{queue.moreBusy
			? 'Loading…'
			: 'Load more · ' + plural(queue.remaining, 'group') + ' left'}</Button
	>
{/if}
<div class="foot between wrap">
	<span
		>{#if queue.ready && !queue.failed && (queue.pending || !queue.remaining)}{plural(
				queue.pending,
				'pending group'
			)}
			{queue.remaining ? 'loaded ' : ''} ·
		{/if}{risk.total} open overall</span
	>
	<div class="row wrap">
		{#if !reviewed && rows.length && queue.ready && !queue.failed}<Button
				variant="link"
				size="sm"
				class="link"
				onclick={() => start(rows[0].id)}
				>{queue.pending < queue.total ? 'Continue review' : 'Start review'}</Button
			>{/if}
		{#if big}<Button
				variant="link"
				size="sm"
				class="link"
				href={routes.rows(Dim.VULNERABILITIES, '')}>All findings <ArrowRight /></Button
			>
		{:else}<Button
				variant="link"
				size="sm"
				class="link"
				onclick={() => {
					maximize();
					if (queue.remaining && !queue.moreBusy) void queue.more();
				}}
				>{queue.remaining ? 'All ' + risk.review_groups + ' groups' : 'Open queue'}
				<ArrowRight /></Button
			>{/if}
	</div>
</div>
<Sheet.Root
	open={!!selected}
	onOpenChange={(v) => {
		if (!v) selectedId = null;
	}}
>
	<Sheet.Content
		onCloseAutoFocus={(e) => restoreFocus?.(e)}
		onkeydown={navigate}
		size="md"
		class="flex flex-col gap-0 p-0"
	>
		{#if selected}
			{@const f = selected}
			{@const canAdvance =
				!reviewed && (position + 1 < rows.length || (queue.remaining > 0 && !queue.pageError))}
			<Sheet.Header class="border-b px-5 py-5 pr-12">
				{#if rows.length > 1}
					<div class="flex items-center gap-2 text-xs text-muted-foreground">
						<Button
							variant="outline"
							size="icon-sm"
							aria-label="Previous group"
							disabled={position === 0}
							onclick={() => move(-1)}><ChevronLeft /></Button
						>
						<span aria-live="polite">Group {position + 1} of {rows.length}</span>
						<Button
							variant="outline"
							size="icon-sm"
							aria-label="Next group"
							disabled={position === rows.length - 1}
							onclick={() => move(1)}><ChevronRight /></Button
						>
					</div>
				{/if}
				<Sheet.Title aria-live="polite" class="wrap-anywhere">{f.name}</Sheet.Title
				><Sheet.Description>{f.target_value} · {severityLabel(f.severity)}</Sheet.Description>
			</Sheet.Header>
			<ScrollArea class="min-h-0 flex-1" bind:viewportRef={viewport}>
				<dl
					class="grid grid-cols-[auto_1fr] gap-x-5 gap-y-4 p-5 text-sm [&_dd]:wrap-anywhere [&_dt]:text-muted-foreground"
				>
					<dt>Findings</dt>
					<dd>{f.finding_count}</dd>
					<dt>Affected</dt>
					<dd>{plural(f.host_count, 'asset')}</dd>
					<dt>Detected</dt>
					<dd>{formatDateTime(f.latest_at ?? f.discovered_at)}</dd>
					<dt>Evidence</dt>
					<dd>{evidenceLabel(f.evidence) || 'Observed'}</dd>
					<dt>{idLabel(f)}</dt>
					<dd>{f.template_id}</dd>
				</dl>
				<div class="flex flex-wrap gap-2 px-5 pb-5">
					<Button variant="outline" size="sm" onclick={() => inspect(f.target_id)}
						>Review target</Button
					>
					<Button variant="outline" size="sm" onclick={() => copySummary(f)}
						><Copy />Copy summary</Button
					>
				</div>
				<p class="px-5 pb-5 text-xs text-muted-foreground">
					{queue.failed
						? 'Review progress unavailable.'
						: canEdit
							? 'Review progress is private. Finding status is unchanged.'
							: 'Saving review progress requires triage access.'}
				</p>
			</ScrollArea>
			<div class="flex flex-wrap items-center justify-between gap-3 border-t p-5">
				<Button
					variant="outline"
					href={ROUTES.scanTab(f.scan_id, 'vulnerabilities', {
						vuln_q: 'template=' + quoteValue(f.template_id),
						vuln_view: 'findings'
					})}>View findings</Button
				>
				{#if canEdit && !queue.failed}
					<div class="flex flex-wrap items-center gap-2">
						<Button
							disabled={queue.busy || queue.failed || queue.moreBusy}
							variant={canAdvance ? 'ghost' : 'default'}
							onclick={() => toggle(f)}
						>
							{reviewed ? 'Move to pending' : 'Mark reviewed'}
						</Button>
						{#if canAdvance}
							<Button
								disabled={queue.busy || queue.failed || queue.moreBusy}
								onclick={() => toggle(f, true)}>Mark reviewed and continue <ArrowRight /></Button
							>
						{/if}
					</div>
				{/if}
			</div>
		{/if}
	</Sheet.Content>
</Sheet.Root>
