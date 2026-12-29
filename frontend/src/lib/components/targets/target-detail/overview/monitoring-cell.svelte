<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import Info from '@lucide/svelte/icons/info';
	import Cell from '$lib/components/cell.svelte';
	import Hint from '$lib/components/hint.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { Switch } from '$lib/components/ui/switch';
	import { NEW_CHECKS_HELP, NEW_CHECKS_LABEL, NEW_CHECKS_TITLE } from '$lib/config/new-checks';
	import { ROUTES } from '$lib/config/routes';
	import { formatShortDate, relativeTime } from '$lib/utilities/dates';
	import type { TargetSummaryRead } from '$lib/types/target-summary';

	interface Props {
		summary: TargetSummaryRead;
		enrichedAt: string | null;
		seedScans: boolean;
		onToggleSeeds: (on: boolean) => void;
		newChecks: boolean;
		onToggleNewChecks: (on: boolean) => void;
		onRefresh: () => void;
		class?: string;
	}

	let {
		summary,
		enrichedAt,
		seedScans,
		onToggleSeeds,
		newChecks,
		onToggleNewChecks,
		onRefresh,
		class: className = ''
	}: Props = $props();

	const switching = $derived<Feature[]>(
		newChecks ? [Feature.TARGETS] : [Feature.TARGETS, Feature.SCANS]
	);

	let monitoring = $derived(summary.monitoring);
	let refused = $derived(newChecks ? summary.new_checks_refused : null);
</script>

<Cell
	skeleton="list"
	id="monitoring"
	title="Monitoring"
	href={ROUTES.schedules}
	hrefLabel="Schedules"
	class={className}
>
	<dl class="flex flex-col gap-1.5 text-sm">
		<div class="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2">
			<dt class="flex h-5 items-center text-xs text-muted-foreground">Schedule</dt>
			<dd class="flex min-w-0 flex-col">
				{#if monitoring}
					<span>{monitoring.cadence}</span>
					{#if monitoring.next_run_at}
						<span class="text-xs text-muted-foreground"
							>next {formatShortDate(monitoring.next_run_at)}</span
						>
					{/if}
				{:else}
					<span>Not scheduled</span>
					<a
						href={ROUTES.schedules}
						class="hit-line text-xs font-medium text-primary hover:text-primary/80"
						>Set a schedule</a
					>
				{/if}
			</dd>
		</div>
		<div class="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2">
			<dt class="flex h-5 items-center text-xs text-muted-foreground">Runs</dt>
			<dd class="tabular-nums">
				{formatCount(summary.scans_total)}{#if summary.first_scan_at}<span
						class="text-muted-foreground"
						>{` · first ${formatShortDate(summary.first_scan_at)}`}</span
					>{/if}
			</dd>
		</div>
		<div class="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2">
			<dt class="flex h-5 items-center text-xs text-muted-foreground">Seeds</dt>
			<dd>
				<label class="flex items-center gap-2">
					<GrantedControl feature={Feature.TARGETS}>
						{#snippet children({ denied, props })}
							<Switch
								{...props}
								checked={seedScans}
								onCheckedChange={onToggleSeeds}
								disabled={denied}
								aria-label="Seed scans of this target"
							/>
						{/snippet}
					</GrantedControl>
					<span class="text-sm"
						>{seedScans ? 'Scans start from stored assets' : 'Stored, not used'}</span
					>
				</label>
			</dd>
		</div>
		<div class="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-2">
			<dt class="flex h-5 items-center text-xs text-muted-foreground">{NEW_CHECKS_LABEL}</dt>
			<dd class="flex min-w-0 flex-col gap-1">
				<label class="flex items-center gap-2">
					<GrantedControl feature={switching}>
						{#snippet children({ denied, props })}
							<Switch
								{...props}
								checked={newChecks}
								onCheckedChange={onToggleNewChecks}
								disabled={denied}
								aria-label={NEW_CHECKS_TITLE}
							/>
						{/snippet}
					</GrantedControl>
					<span class="text-sm"
						>{newChecks
							? refused
								? 'Stopped'
								: summary.last_completed_at
									? 'Monitored'
									: 'Waits for a completed scan'
							: 'Not monitored'}</span
					>
					<Hint text={NEW_CHECKS_HELP}>
						{#snippet child(props)}
							<span {...props} class="flex h-5 items-center text-muted-foreground">
								<Info class="size-3.5" />
							</span>
						{/snippet}
					</Hint>
				</label>
				{#if refused}
					<span class="text-xs text-warning">{refused}</span>
				{/if}
			</dd>
		</div>
	</dl>
	{#snippet footer()}
		<span>{enrichedAt ? `Enriched ${relativeTime(enrichedAt)}` : 'Not enriched'}</span>
		{#if may(Feature.TARGETS)}
			<button
				type="button"
				class="hit-line font-medium text-primary hover:text-primary/80"
				onclick={onRefresh}
			>
				Refresh
			</button>
		{/if}
	{/snippet}
</Cell>
