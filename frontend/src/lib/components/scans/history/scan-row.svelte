<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { REVEAL_SM, rowPadding, rowTone } from '$lib/components/scans/results/table/columns';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import GitCompare from '@lucide/svelte/icons/git-compare';
	import Play from '@lucide/svelte/icons/play';
	import Pause from '@lucide/svelte/icons/pause';
	import Ban from '@lucide/svelte/icons/ban';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import Hint from '$lib/components/hint.svelte';
	import { ROUTES } from '$lib/config/routes';
	import { REFUSAL } from '$lib/config/compare';
	import { relativeTime, formatDateTime } from '$lib/utilities/dates';
	import { durationLabel, isLiveStatus, isOpenStatus } from '$lib/utilities/scan-status';
	import { INTENSITY_LABELS, type Intensity } from '$lib/types/scan-engine';
	import type { ScanRead, ScanTargetTrend } from '$lib/types/scan';
	import { COL, actionsTone } from './columns';
	import { historyPrefs } from './prefs.svelte';
	import TargetCell from './target-cell.svelte';
	import StatusCell from './status-cell.svelte';
	import SeverityChips from './severity-chips.svelte';
	import AssetsCell from './assets-cell.svelte';
	import ChangeCell from './change-cell.svelte';
	import RunBrief from './run-brief.svelte';

	interface Props {
		projectId: string;
		scan: ScanRead;
		showTarget: boolean;
		trend?: ScanTargetTrend;
		now: number;
		expanded: boolean;
		/** Position among the visible rows, for the keyboard cursor. */
		index: number;
		focused: boolean;
		selected: boolean;
		nested?: boolean;
		earlierOpen?: boolean;
		onEarlier?: () => void;
		onToggle: () => void;
		onSelect: () => void;
		onOpen: () => void;
		onCompare: () => void;
		onRescan?: () => void;
		onPause: () => void;
		onResume: () => void;
		onCancel: () => void;
		onDelete: () => void;
		onJump: (scanId: string) => void;
		onChanged: () => void;
		onTagFilter?: (name: string) => void;
	}

	let {
		projectId,
		scan,
		showTarget,
		trend,
		now,
		expanded,
		index,
		focused,
		selected,
		nested = false,
		earlierOpen = false,
		onEarlier,
		onTagFilter,
		onToggle,
		onSelect,
		onOpen,
		onCompare,
		onRescan: rescanProp,
		onPause,
		onResume,
		onCancel,
		onDelete,
		onJump,
		onChanged
	}: Props = $props();

	let live = $derived(isLiveStatus(scan.status));
	let open = $derived(isOpenStatus(scan.status));
	let highlight = $state<string | null>(null);
	let compact = $derived(historyPrefs.density === 'compact');
	let started = $derived(scan.started_at ?? scan.created_at);
	const PAUSE_COST = 'Running stages restart on resume.';
	let compareRefusal = $derived(scan.is_first_scan ? REFUSAL.NO_EARLIER_RUN : null);
	const scans = $derived(may(Feature.SCANS));
	const deletes = $derived(may(Feature.DELETE));
	const onRescan = $derived(scans ? rescanProp : undefined);
	const controls = $derived(scans && open);
</script>

<div
	id="scan-row-{scan.id}"
	role="none"
	class="group relative border-b border-border/60 transition-colors
		{expanded ? 'bg-muted/25' : ''} {selected ? 'bg-primary/5' : ''}"
>
	{#if nested}
		<span class="absolute top-0 bottom-0 left-6 w-px bg-border" aria-hidden="true"></span>
	{/if}
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<div
		class="group/row flex cursor-pointer items-center gap-3 px-4 {rowPadding(
			compact ? 'compact' : 'cozy'
		)} transition-colors {rowTone(false, focused)} {nested ? 'pl-10' : ''}"
		role="row"
		tabindex="-1"
		data-scan-row-index={index}
		onclick={onOpen}
	>
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div class="{COL.select} flex items-center" role="cell" onclick={(e) => e.stopPropagation()}>
			<Checkbox
				checked={selected}
				onCheckedChange={onSelect}
				aria-label="Select scan of {scan.execution_config.target_value}"
				class="transition-opacity {selected ? '' : REVEAL_SM}"
			/>
		</div>
		<div class={COL.target} role="cell">
			<TargetCell
				{scan}
				{showTarget}
				{trend}
				{now}
				{earlierOpen}
				{onEarlier}
				{onJump}
				{onTagFilter}
			/>
		</div>
		<div class={COL.status} role="cell"><StatusCell {scan} /></div>
		<div class={COL.findings} role="cell">
			<SeverityChips
				{projectId}
				scanId={scan.id}
				findings={scan.findings}
				live={open}
				{highlight}
			/>
		</div>
		{#if historyPrefs.shows('assets')}
			<div class={COL.assets} role="cell"><AssetsCell {scan} /></div>
		{/if}
		{#if historyPrefs.shows('change')}
			<div class={COL.change} role="cell"><ChangeCell {projectId} {scan} {onCompare} /></div>
		{/if}
		{#if showTarget && historyPrefs.shows('engine')}
			<div class={COL.engine} role="cell">
				<Hint text={scan.engine_name}>
					{#snippet child(props)}
						<div {...props} class="truncate text-sm">{scan.engine_name}</div>
					{/snippet}
				</Hint>
				<div class="text-2xs text-muted-foreground">
					{INTENSITY_LABELS[scan.execution_config.intensity as Intensity] ??
						scan.execution_config.intensity}
				</div>
			</div>
		{/if}
		{#if historyPrefs.shows('duration')}
			<div
				class="{COL.duration} font-mono text-xs tabular-nums {live
					? 'text-info'
					: 'text-muted-foreground'}"
				role="cell"
			>
				{durationLabel(scan, now)}
			</div>
		{/if}
		<div class="{COL.started} text-xs text-muted-foreground tabular-nums" role="cell">
			<Hint text={formatDateTime(started)}>
				{#snippet child(props)}
					<span {...props}>{relativeTime(started)}</span>
				{/snippet}
			</Hint>
		</div>
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div
			class="{COL.actions} {actionsTone({ selected, expanded, focused })} items-center gap-0.5"
			role="cell"
			onclick={(e) => e.stopPropagation()}
		>
			<Button
				variant="ghost"
				size="icon"
				class="size-7"
				aria-label={expanded ? 'Collapse scan brief' : 'Expand scan brief'}
				aria-expanded={expanded}
				onclick={onToggle}
			>
				<ChevronDown class="size-4 transition-transform {expanded ? 'rotate-180' : ''}" />
			</Button>
			<DropdownMenu.Root>
				<DropdownMenu.Trigger>
					{#snippet child({ props })}
						<Button {...props} variant="ghost" size="icon" class="size-7" aria-label="Scan actions">
							<Ellipsis class="size-4" />
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end" class="w-52">
					<DropdownMenu.Item onSelect={onOpen}><ExternalLink /> Open results</DropdownMenu.Item>
					<Hint text={compareRefusal} side="left">
						{#snippet child(props)}
							<div {...props}>
								<DropdownMenu.Item onSelect={onCompare} disabled={!!compareRefusal}>
									<GitCompare /> Compare with previous
								</DropdownMenu.Item>
							</div>
						{/snippet}
					</Hint>
					{#if controls || onRescan || deletes}
						<DropdownMenu.Separator />
					{/if}
					{#if scans && scan.status === 'paused'}
						<DropdownMenu.Item onSelect={onResume}><Play /> Resume</DropdownMenu.Item>
					{:else if scans && scan.status === 'running'}
						<Hint text={PAUSE_COST} side="left">
							{#snippet child(props)}
								<div {...props}>
									<DropdownMenu.Item onSelect={onPause}><Pause /> Pause</DropdownMenu.Item>
								</div>
							{/snippet}
						</Hint>
					{/if}
					{#if controls}
						<DropdownMenu.Item onSelect={onCancel}><Ban /> Cancel</DropdownMenu.Item>
					{:else if !open && onRescan}
						<DropdownMenu.Item onSelect={onRescan}><Play /> Rescan</DropdownMenu.Item>
					{/if}
					{#if (controls || onRescan) && deletes}
						<DropdownMenu.Separator />
					{/if}
					{#if deletes}
						<DropdownMenu.Item variant="destructive" onSelect={onDelete}
							><Trash2 /> Delete</DropdownMenu.Item
						>
					{/if}
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		</div>
	</div>
	{#if expanded}
		<div class="px-4 pt-1 pb-4 {nested ? 'pl-10' : 'sm:pl-13'}" role="row">
			<div role="cell">
				<RunBrief {projectId} {scan} {now} {onChanged} onHover={(s) => (highlight = s)} />
				<div class="mt-3 flex flex-wrap items-center gap-2">
					<Button size="sm" class="h-8 gap-1.5" href={ROUTES.scan(scan.id)}>
						<ExternalLink class="size-3.5" /> Open results
					</Button>
					<Hint text={compareRefusal}>
						{#snippet child(props)}
							<span {...props} class="inline-flex">
								<Button
									size="sm"
									variant="outline"
									class="h-8 gap-1.5"
									disabled={!!compareRefusal}
									onclick={onCompare}
								>
									<GitCompare class="size-3.5" /> Compare with previous
								</Button>
							</span>
						{/snippet}
					</Hint>
					{#if scans && scan.status === 'running'}
						<Hint text={PAUSE_COST}>
							{#snippet child(props)}
								<Button
									{...props}
									size="sm"
									variant="outline"
									class="h-8 gap-1.5"
									onclick={onPause}
								>
									<Pause class="size-3.5" /> Pause
								</Button>
							{/snippet}
						</Hint>
					{:else if scans && scan.status === 'paused'}
						<Button size="sm" variant="outline" class="h-8 gap-1.5" onclick={onResume}>
							<Play class="size-3.5" /> Resume
						</Button>
					{/if}
					{#if controls}
						<Button size="sm" variant="outline" class="h-8 gap-1.5" onclick={onCancel}>
							<Ban class="size-3.5" /> Cancel
						</Button>
					{:else if !open && onRescan}
						<Button size="sm" variant="outline" class="h-8 gap-1.5" onclick={onRescan}>
							<Play class="size-3.5" /> Rescan
						</Button>
					{/if}
				</div>
			</div>
		</div>
	{/if}
</div>
