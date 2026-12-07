<script lang="ts">
	import BookmarkCheckIcon from '@lucide/svelte/icons/bookmark-check';
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import RadarIcon from '@lucide/svelte/icons/radar';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import Hint from '$lib/components/hint.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		REVEAL,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import ProgramAvatar from './program-avatar.svelte';
	import { PROGRAM_LEAD_COLUMNS } from './columns';
	import {
		SCOPE_GAP_CELL_LABELS,
		SCOPE_GAP_LABELS,
		SUBMISSION_STATE_LABELS,
		ScopeGap,
		formatPayout
	} from '$lib/config/bounty-programs';
	import { stopProp } from '$lib/utilities';
	import { formatShortDate } from '$lib/utilities/dates';
	import { externalHref } from '$lib/utilities/links';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import {
		ProgramState,
		ScopeAccess,
		SubmissionState,
		type BountyProgram
	} from '$lib/types/bounty-program';

	interface Props {
		program: BountyProgram;
		columns: TableColumn[];
		active?: boolean;
		onOpen: (program: BountyProgram) => void;
	}

	let { program, columns, active = false, onOpen }: Props = $props();

	const TAG = 'h-4 gap-1 px-1.5 text-2xs';

	const isPrivate = $derived(program.program_state === ProgramState.Private);
	const isOpen = $derived(program.submission_state === SubmissionState.Open);
	const stateKnown = $derived(program.submission_state !== SubmissionState.Unknown);
	const payout = $derived(
		formatPayout(program.min_payout, program.max_payout, program.payout_currency)
	);
	const reward = $derived(payout ?? (program.offers_bounties ? 'Bounty' : 'VDP'));
	const scopeTotal = $derived(program.in_scope_count + program.out_of_scope_count);
	const scopeGap = $derived(
		program.scope_access === ScopeAccess.Denied
			? ScopeGap.NotShared
			: program.scopes_synced_at === null
				? ScopeGap.NotFetched
				: scopeTotal === 0
					? ScopeGap.Empty
					: null
	);
	const tagged = $derived(
		program.watched ||
			program.imported_count > 0 ||
			isPrivate ||
			program.joined ||
			(stateKnown && !isOpen)
	);
	const href = $derived(externalHref(program.url));
</script>

{#snippet count(n: number)}
	<span class="text-xs leading-5 tabular-nums {n ? '' : 'text-muted-foreground'}">
		{formatCount(n)}
	</span>
{/snippet}

<div
	class="group flex items-start gap-3 border-b px-4 py-3 text-sm transition-colors last:border-b-0 {rowTone(
		active,
		false
	)}"
	role="row"
	tabindex="0"
	onclick={() => onOpen(program)}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen(program);
		}
	}}
>
	<div role="cell" class="flex min-w-0 flex-1 items-start gap-3 {PROGRAM_LEAD_COLUMNS[0].width}">
		<ProgramAvatar name={program.name} picture={program.profile_picture} />
		<div class="min-w-0 flex-1">
			<div class="flex flex-wrap items-center gap-x-2 gap-y-0.5 leading-5">
				<span class="text-sm font-medium wrap-anywhere">{program.name}</span>
				<span class="font-mono text-xs wrap-anywhere text-muted-foreground">@{program.handle}</span>
				{#if program.bookmarked && program.follow_label}
					<Hint text={program.follow_label}>
						{#snippet child(props)}
							<span {...props} class="flex h-5 items-center">
								<BookmarkCheckIcon
									class="size-3.5 text-warning"
									aria-label={program.follow_label}
								/>
							</span>
						{/snippet}
					</Hint>
				{/if}
			</div>
			{#if tagged}
				<div class="mt-1 flex flex-wrap items-center gap-1.5">
					{#if program.watched}
						<Badge variant="info" class={TAG}>
							<RadarIcon class="size-2.5" />
							Watching
						</Badge>
					{/if}
					{#if program.imported_count > 0}
						<Badge variant="success" class={TAG}>
							{plural(program.imported_count, 'target')}
						</Badge>
					{/if}
					{#if isPrivate}
						<Badge variant="info" class={TAG}>{program.raw_state_label}</Badge>
					{:else if program.joined}
						<Badge variant="outline" class={TAG}>Joined</Badge>
					{/if}
					{#if stateKnown && !isOpen}
						<Badge variant="outline" class={TAG}>
							{SUBMISSION_STATE_LABELS[program.submission_state]}
						</Badge>
					{/if}
				</div>
			{/if}
			<div class="mt-1 text-xs wrap-anywhere text-muted-foreground sm:hidden">
				{program.platform_label} · {scopeGap
					? SCOPE_GAP_LABELS[scopeGap]
					: `${formatCount(program.in_scope_count)} in scope`} · {reward}
			</div>
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'platform'}
				<div class="min-w-0">
					<div class="text-xs leading-5">{program.platform_label}</div>
					{#if program.source_labels.length}
						<div class="text-2xs text-muted-foreground">{program.source_labels.join(', ')}</div>
					{/if}
				</div>
			{:else if column.key === 'in'}
				{#if scopeGap}
					<span class="text-xs leading-5 whitespace-nowrap text-muted-foreground">
						{SCOPE_GAP_CELL_LABELS[scopeGap]}
					</span>
				{:else}
					{@render count(program.in_scope_count)}
				{/if}
			{:else if column.key === 'out'}
				{#if !scopeGap}{@render count(program.out_of_scope_count)}{/if}
			{:else if column.key === 'scannable'}
				{#if !scopeGap}{@render count(program.importable_count)}{/if}
			{:else if column.key === 'reward'}
				<span class="text-xs leading-5 tabular-nums {payout ? '' : 'text-muted-foreground'}">
					{reward}
				</span>
			{:else if column.key === 'harbor'}
				{#if program.safe_harbor}
					<span class="text-xs leading-5 capitalize">{program.safe_harbor}</span>
				{/if}
			{:else if column.key === 'since'}
				{#if program.started_accepting_at}
					<span class="text-xs leading-5 whitespace-nowrap text-muted-foreground">
						{formatShortDate(program.started_accepting_at)}
					</span>
				{/if}
			{/if}
		</div>
	{/each}

	<div role="cell" class="{ACTIONS_PIN} {pinTone(active, false)}">
		<div class={ACTIONS_BODY}>
			{#if href}
				<Hint text="Open on {program.platform_label}">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="size-7 transition-opacity {REVEAL}"
							aria-label="Open {program.name} on {program.platform_label}"
							{href}
							target="_blank"
							rel="noopener noreferrer"
							onclick={stopProp}
						>
							<ExternalLinkIcon class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
		</div>
	</div>
</div>
