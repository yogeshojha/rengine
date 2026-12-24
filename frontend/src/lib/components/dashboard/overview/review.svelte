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
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import type { useQueue } from './queue.svelte';
	import { returnFocus } from './focus';
	import ReviewHistory from './review-history.svelte';
	import Hint from '$lib/components/hint.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { severityLabel } from '$lib/config/vulnerabilities';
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
		projectId,
		maximize,
		inspect,
		big = false,
		expand,
		queue
	}: {
		risk: DashboardRisk;
		projectId: string;
		maximize: () => void;
		inspect: (id: string) => void;
		big?: boolean;
		expand: Snippet;
		queue: ReturnType<typeof useQueue>;
	} = $props();
	const routes = useScopedRoutes();
	let selectedId = $state<DashboardFinding['id'] | null>(null);
	let restoreFocus: ReturnType<typeof returnFocus> | undefined;
	function start(id: string) {
		restoreFocus = returnFocus();
		selectedId = id;
	}
	let rows = $derived(queue.rows);
	const reviewed = $derived(queue.tab === 'reviewed');
	const canEdit = $derived(may(Feature.TRIAGE));
	const marked = (f: DashboardFinding) => queue.marked(f);
	const ownedByOther = (f: DashboardFinding) =>
		!!queue.events[f.id]?.owner_id && queue.events[f.id]?.owner_id !== auth.user?.id;
	const statuses = $derived([
		{ id: 'pending', label: 'Pending' },
		...(!queue.personal ? [{ id: 'mine', label: 'Mine' }] : []),
		{ id: 'reviewed', label: 'Reviewed' }
	] as const);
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
	async function toggle(f: DashboardFinding, advance = false) {
		const next = advance ? rows[position + 1]?.id : null;
		const undo = marked(f);
		const personal = queue.personal;
		if (personal) queue.markPrivate(f);
		else if (!(await queue.change(f, undo ? 'reopen' : 'review'))) return;
		if (selectedId === f.id) selectedId = next ?? null;
		const version = queue.events[f.id]?.id;
		toast.success(
			(undo ? 'Moved to pending' : 'Marked reviewed') +
				(personal ? ' in this browser' : ' for the team'),
			{
				action: {
					label: 'Undo',
					onClick: () => {
						if (
							personal !== queue.personal ||
							marked(f) === undo ||
							(!personal && version !== queue.events[f.id]?.id)
						)
							return;
						if (personal) queue.markPrivate(f);
						else void queue.change(f, undo ? 'review' : 'reopen');
					}
				}
			}
		);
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
		<Choices
			label="Review status"
			value={queue.tab}
			onSelect={(v) => {
				if (v === 'pending' || v === 'mine' || v === 'reviewed') queue.tab = v;
			}}
			items={statuses}
		/>
		{@render expand()}
	</div>
</div>
<div class="reviewMode between wrap">
	<Choices
		label="Review scope"
		value={queue.personal ? 'private' : 'team'}
		items={[
			{ id: 'team', label: 'Team' },
			{ id: 'private', label: 'Personal' }
		]}
		onSelect={(v) => queue.setPersonal(v === 'private')}
	/>
	<span class="sub"
		>{queue.personal
			? 'Private to this browser'
			: queue.busy
				? 'Updating team activity…'
				: 'Shared with this project'}</span
	>
</div>
{#if !queue.personal && queue.failed}
	<div class="empty">
		Team activity unavailable<Button variant="link" onclick={() => queue.refresh()}>Retry</Button>
	</div>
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
							>{f.target_value}{#if !queue.personal && queue.events[f.id]}
								· {queue.events[f.id].owner ??
									(reviewed
										? 'Reviewed by ' + (queue.events[f.id].actor ?? 'former member')
										: 'Unassigned')}{/if}{#if big}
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
{:else}
	<div class="empty">
		<strong
			>{reviewed
				? 'No reviewed groups'
				: queue.tab === 'mine'
					? 'No groups assigned to you'
					: 'No pending groups'}</strong
		>
		<span class="sub"
			>{queue.remaining
				? 'Load the remaining groups to check the full queue.'
				: reviewed
					? 'Review progress is separate from finding status.'
					: 'All open findings remain available.'}</span
		>
	</div>
{/if}
{#if queue.remaining && big}
	<Button
		variant="link"
		class="link"
		disabled={queue.moreBusy || (!queue.personal && queue.busy)}
		onclick={() => queue.more()}
		>{queue.moreBusy ? 'Loading…' : 'Load more · ' + queue.remaining + ' groups left'}</Button
	>
{/if}
<div class="foot between wrap">
	<span
		>{plural(queue.pending, 'pending group')}
		{queue.remaining ? 'loaded' : ''} · {risk.total} open overall</span
	>
	<div class="row wrap">
		{#if !reviewed && rows.length && (queue.personal || !queue.failed)}<Button
				variant="link"
				size="sm"
				class="link"
				onclick={() => start(rows[0].id)}>Start review</Button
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
					{queue.personal
						? 'Personal marks stay in this browser.'
						: 'Team reviews are visible to project members.'} Reviewing a group leaves finding status
					unchanged.
				</p>
				{#if !queue.personal}
					{@const event = queue.events[f.id]}
					<div class="flex flex-wrap gap-2 items-center p-5 text-xs">
						{#if !reviewed}
							<span>{event?.owner ? 'Assigned to ' + event.owner : 'Unassigned'}</span>
							{#if canEdit && (!ownedByOther(f) || auth.user?.is_superuser)}
								<Button
									variant="outline"
									size="sm"
									disabled={queue.busy || queue.failed}
									onclick={() => queue.change(f, event?.owner_id ? 'release' : 'claim')}
									>{event?.owner_id ? 'Release' : 'Assign to me'}</Button
								>
							{/if}
						{/if}
						{#if !canEdit}<span>Team review requires triage access.</span>{/if}
					</div>
					{#if event}{#key event.id}<ReviewHistory {projectId} {event} />{/key}{/if}
				{/if}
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
					{#if queue.personal || (canEdit && !ownedByOther(f))}<Button
							disabled={!queue.personal && (queue.busy || queue.failed)}
							variant={canAdvance ? 'ghost' : 'default'}
							onclick={() => toggle(f)}
							>{marked(f)
								? 'Move to pending'
								: queue.personal
									? 'Mark reviewed'
									: canAdvance
										? 'Review & close'
										: 'Review for team'}</Button
						>
						{#if canAdvance}<Button
								disabled={!queue.personal && (queue.busy || queue.failed)}
								onclick={() => toggle(f, true)}
								>{queue.personal ? 'Mark & next' : 'Review for team & next'} <ArrowRight /></Button
							>{/if}{/if}
				</div>
			</div>
		{/if}
	</Sheet.Content>
</Sheet.Root>
