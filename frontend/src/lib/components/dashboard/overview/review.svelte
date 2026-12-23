<script lang="ts">
	import { toast } from 'svelte-sonner';
	import type { Snippet } from 'svelte';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Copy from '@lucide/svelte/icons/copy';
	import * as Sheet from '$lib/components/ui/sheet';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Button } from '$lib/components/ui/button';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { ROUTES } from '$lib/config/routes';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import { auth } from '$lib/stores/auth.svelte';
	import { severityLabel, Severity } from '$lib/config/vulnerabilities';
	import { evidenceLabel } from '$lib/config/evidence';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { relativeTime, formatDateTime } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { quoteValue } from '$lib/utilities/query-lexer';
	import type { DashboardFinding, DashboardRisk } from '$lib/types/dashboard';
	import Choices from './choices.svelte';
	import { useScopedRoutes } from '../scope-links';
	import { tones, needsReview } from './report';

	let {
		risk,
		projectId,
		maximize,
		inspect,
		big = false,
		expand,
		reviewed = $bindable(false),
		checked = $bindable([])
	}: {
		risk: DashboardRisk;
		projectId: string;
		maximize: () => void;
		inspect: (id: string) => void;
		big?: boolean;
		expand: Snippet;
		reviewed?: boolean;
		checked?: string[];
	} = $props();
	const routes = useScopedRoutes();
	let selectedId = $state<DashboardFinding['id'] | null>(null);
	let key = $derived(
		auth.user ? STORAGE_KEYS.dashboardReviewed + ':' + auth.user.id + ':' + projectId : null
	);
	$effect(() => {
		if (big || !key) return;
		try {
			const stored = JSON.parse(localStorage.getItem(key) ?? '[]');
			checked = Array.isArray(stored) ? stored.filter((id) => typeof id === 'string') : [];
		} catch {
			checked = [];
		}
	});
	const signature = (f: DashboardFinding) =>
		[f.id, f.finding_count, f.host_count, f.latest_at].join(':');
	const marked = (f: DashboardFinding) => checked.includes(signature(f));
	let groups = $derived(
		risk.queue
			.filter(needsReview)
			.sort(
				(a, b) =>
					Number(b.severity === Severity.CRITICAL) - Number(a.severity === Severity.CRITICAL) ||
					b.host_count - a.host_count ||
					Date.parse(b.latest_at ?? b.discovered_at) - Date.parse(a.latest_at ?? a.discovered_at)
			)
	);
	let rows = $derived(groups.filter((f) => marked(f) === reviewed));
	let position = $derived(rows.findIndex((f) => f.id === selectedId));
	let selected = $derived(rows[position]);
	function move(by: number) {
		if (rows[position + by]) selectedId = rows[position + by].id;
	}
	function navigate(event: KeyboardEvent) {
		if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
		if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
		event.stopPropagation();
		event.preventDefault();
		move(event.key === 'ArrowLeft' ? -1 : 1);
	}
	const sum = (items: DashboardFinding[]) => items.reduce((n, f) => n + f.finding_count, 0);
	let pending = $derived(sum(groups.filter((f) => !marked(f))));
	let priority = $derived(
		groups.some((f) => f.severity !== Severity.CRITICAL && f.severity !== Severity.HIGH)
	);
	let capped = $derived(
		risk.by_severity
			.filter((s) => s.severity === Severity.CRITICAL || s.severity === Severity.HIGH)
			.reduce((n, s) => n + s.count, 0) >
			sum(groups.filter((f) => f.severity === Severity.CRITICAL || f.severity === Severity.HIGH))
	);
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
			'Check · ' + f.template_id
		];
		if (await writeClipboard(text.join('\n'))) toast.success('Finding summary copied');
		else toast.error('Could not copy finding summary');
	}
	function toggle(f: DashboardFinding, advance = false) {
		const next = advance ? rows[position + 1]?.id : null;
		const id = signature(f),
			undo = marked(f);
		checked = undo ? checked.filter((x) => x !== id) : [...checked, id].slice(-1000);
		selectedId = next ?? null;
		if (key)
			try {
				localStorage.setItem(key, JSON.stringify(checked));
			} catch {
				toast.error('Review saved for this session only');
				return;
			}
		toast.success(undo ? 'Moved to pending' : 'Marked as reviewed', {
			action: {
				label: 'Undo',
				onClick: () => {
					if (marked(f) !== undo) toggle(f);
				}
			}
		});
	}
</script>

<div class="cap between">
	<div>
		<h2><button onclick={maximize}>Review queue</button></h2>
		<span class="sub"
			>{capped ? 'Showing ' : ''}{plural(sum(rows), 'finding')} in {plural(rows.length, 'group')} · {priority
				? 'Priority findings'
				: 'Critical and high'}</span
		>
	</div>
	<div class="row magtools">
		<Choices
			label="Review status"
			value={reviewed ? 'reviewed' : 'pending'}
			onSelect={(v) => (reviewed = v === 'reviewed')}
			items={[
				{ id: 'pending', label: 'Pending' },
				{ id: 'reviewed', label: 'Reviewed' }
			]}
		/>
		{@render expand()}
	</div>
</div>
{#if rows.length}
	<div class="qhead">
		<span>Severity</span><span>Finding / Target</span><span>Affected</span><span>Detected</span>
	</div>
	{#each rows.slice(0, big ? rows.length : 5) as f (f.id)}
		<button class="qrow" onclick={() => (selectedId = f.id)}>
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
		</button>
	{/each}
{:else}
	<div class="empty">
		<strong>{reviewed ? 'No reviewed groups' : 'No pending groups'}</strong><span class="sub"
			>{reviewed
				? 'Reviews are saved in this browser.'
				: 'Open findings remain available below.'}</span
		>
	</div>
{/if}
<div class="foot between wrap">
	<span>{pending} pending · {risk.total} open overall</span>
	<div class="row wrap">
		{#if !reviewed && rows.length}<Button
				variant="link"
				size="sm"
				class="link"
				onclick={() => (selectedId = rows[0].id)}>Start review</Button
			>{/if}
		{#if big}<Button
				variant="link"
				size="sm"
				class="link"
				href={routes.rows(Dim.VULNERABILITIES, '')}>All findings <ArrowRight /></Button
			>
		{:else}<Button variant="link" size="sm" class="link" onclick={maximize}
				>Open queue <ArrowRight /></Button
			>{/if}
	</div>
</div>
<Sheet.Root
	open={!!selected}
	onOpenChange={(v) => {
		if (!v) selectedId = null;
	}}
>
	<Sheet.Content onkeydown={navigate} size="md" class="flex flex-col gap-0 p-0">
		{#if selected}
			{@const f = selected}
			{@const canAdvance = !marked(f) && position + 1 < rows.length}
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
			<ScrollArea class="min-h-0 flex-1">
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
					<dt>Check</dt>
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
				<p class="px-5 text-xs text-muted-foreground">
					Review marks are private to this browser. Finding status stays unchanged.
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
				<div class="flex flex-wrap items-center gap-2">
					<Button variant={canAdvance ? 'ghost' : 'default'} onclick={() => toggle(f)}
						>{marked(f) ? 'Move to pending' : 'Mark reviewed'}</Button
					>
					{#if canAdvance}<Button onclick={() => toggle(f, true)}
							>Mark &amp; next <ArrowRight /></Button
						>{/if}
				</div>
			</div>
		{/if}
	</Sheet.Content>
</Sheet.Root>
