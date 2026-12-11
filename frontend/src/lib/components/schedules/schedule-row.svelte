<script lang="ts">
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import Pause from '@lucide/svelte/icons/pause';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Play from '@lucide/svelte/icons/play';
	import Radar from '@lucide/svelte/icons/radar';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import Hint from '$lib/components/hint.svelte';
	import CheckFailure from '$lib/components/settings/check-failure.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		REVEAL,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import { SCHEDULE_LEAD_COLUMNS } from './columns';
	import { describeCron } from './cron';
	import { Feature } from '$lib/config/features';
	import { stopProp } from '$lib/utilities';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { may } from '$lib/utilities/features';
	import { plural } from '$lib/utilities/strings';
	import { SCHEDULE_STATUS_LABELS, type ScanScheduleRead } from '$lib/types/scan-schedule';

	interface Props {
		schedule: ScanScheduleRead;
		columns: TableColumn[];
		/** the table carries a selection column */
		selectable?: boolean;
		checked?: boolean;
		onCheck: () => void;
		onEdit: () => void;
		onRunNow: () => void;
		onTogglePause: () => void;
		onDelete: () => void;
	}

	let {
		schedule,
		columns,
		selectable = false,
		checked = false,
		onCheck,
		onEdit,
		onRunNow,
		onTogglePause,
		onDelete
	}: Props = $props();

	const paused = $derived(schedule.status === 'paused');
	const completed = $derived(schedule.status === 'completed');
	const cadence = $derived(
		(schedule.schedule_type === 'cron' && describeCron(schedule.cron_expression)) ||
			schedule.cadence
	);
	const targetCount = $derived(schedule.targets.length || schedule.target_ids.length);
	const editable = $derived(may(Feature.SCAN_SETUP));

	function formatNext(iso: string): string {
		const date = new Date(iso);
		return new Intl.DateTimeFormat('en-US', {
			timeZone: schedule.timezone,
			year: date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric',
			month: 'short',
			day: 'numeric',
			hour: '2-digit',
			minute: '2-digit',
			hourCycle: 'h23'
		}).format(date);
	}

	function open() {
		if (editable) onEdit();
	}
</script>

{#snippet state()}
	{#if paused}
		<span class="inline-flex items-center gap-2">
			<span class="size-2 shrink-0 rounded-full bg-warning" aria-hidden="true"></span>
			{SCHEDULE_STATUS_LABELS.paused}
		</span>
	{:else if completed}
		<span class="text-muted-foreground">{SCHEDULE_STATUS_LABELS.completed}</span>
	{:else if schedule.next_run_at}
		<span class="tabular-nums">{formatNext(schedule.next_run_at)}</span>
	{/if}
{/snippet}

<div
	class="group flex items-start gap-3 border-b px-4 py-3 text-sm transition-colors last:border-b-0 {rowTone(
		false,
		false
	)}"
	role="row"
	tabindex="0"
	onclick={open}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			open();
		}
	}}
>
	{#if selectable}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div role="cell" class="hidden h-5 w-4 shrink-0 items-center sm:flex" onclick={stopProp}>
			<Checkbox
				{checked}
				onCheckedChange={onCheck}
				aria-label="Select {schedule.name}"
				class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
			/>
		</div>
	{/if}

	<div role="cell" class="min-w-0 flex-1 {SCHEDULE_LEAD_COLUMNS[0].width}">
		<div class="text-sm leading-5 font-medium wrap-anywhere">{schedule.name}</div>
		<CheckFailure message={schedule.last_error} />
		<div class="mt-1 text-xs wrap-anywhere text-muted-foreground sm:hidden">
			{cadence} · {@render state()}
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'cadence'}
				<div class="min-w-0 text-xs leading-5">
					<div class="wrap-anywhere">{cadence}</div>
					<div class="text-2xs wrap-anywhere text-muted-foreground">
						{schedule.timezone}
						{#if schedule.timezone_stale}
							<Hint
								text="The instance timezone changed. This schedule fires in {schedule.timezone}."
							>
								{#snippet child(props)}
									<span {...props} class="ml-1 inline-flex">
										<Badge variant="warning" class="h-4 px-1.5 text-2xs">Timezone changed</Badge>
									</span>
								{/snippet}
							</Hint>
						{/if}
					</div>
				</div>
			{:else if column.key === 'targets'}
				<div class="min-w-0 text-xs leading-5">
					{#if schedule.targets.length}
						<span class="font-mono wrap-anywhere">{schedule.targets[0].target_value}</span>
						{#if schedule.targets.length > 1}
							<Hint
								text={schedule.targets
									.slice(1)
									.map((t) => t.target_value)
									.join(', ')}
							>
								{#snippet child(props)}
									<span {...props} class="text-muted-foreground tabular-nums">
										+{schedule.targets.length - 1}
									</span>
								{/snippet}
							</Hint>
						{/if}
					{:else}
						<span class="tabular-nums">{plural(targetCount, 'target')}</span>
					{/if}
				</div>
			{:else if column.key === 'engine'}
				<div class="min-w-0 text-xs leading-5">
					<div class="wrap-anywhere">{schedule.engine_name}</div>
					{#if schedule.context_name}
						<div class="text-2xs wrap-anywhere text-muted-foreground">{schedule.context_name}</div>
					{/if}
				</div>
			{:else if column.key === 'next'}
				<span class="text-xs leading-5">{@render state()}</span>
			{:else if column.key === 'last'}
				<div class="min-w-0 text-xs leading-5">
					{#if schedule.last_run_at}
						<Hint text={formatDateTime(schedule.last_run_at)}>
							{#snippet child(props)}
								<span {...props} class="whitespace-nowrap"
									>{relativeTime(schedule.last_run_at)}</span
								>
							{/snippet}
						</Hint>
					{/if}
					{#if schedule.total_run_count}
						<div class="text-2xs text-muted-foreground tabular-nums">
							{plural(schedule.total_run_count, 'run')}
						</div>
					{/if}
				</div>
			{/if}
		</div>
	{/each}

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{ACTIONS_PIN} {pinTone(false, false)}" onclick={stopProp}>
		<div class={ACTIONS_BODY}>
			{#if may(Feature.SCANS)}
				<Hint text="Run now">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
							aria-label="Run {schedule.name} now"
							onclick={onRunNow}
						>
							<Radar class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
			{#if may(Feature.SCANS) || editable}
				<DropdownMenu.Root>
					<DropdownMenu.Trigger>
						{#snippet child({ props })}
							<Button
								{...props}
								variant="ghost"
								size="icon"
								class="size-7"
								aria-label="Actions for {schedule.name}"
							>
								<Ellipsis class="size-4" />
							</Button>
						{/snippet}
					</DropdownMenu.Trigger>
					<DropdownMenu.Content align="end" class="w-44">
						{#if may(Feature.SCANS)}
							<DropdownMenu.Item onclick={onRunNow}>
								<Radar /> Run now
							</DropdownMenu.Item>
						{/if}
						{#if editable}
							<DropdownMenu.Item onclick={onEdit}>
								<Pencil /> Edit
							</DropdownMenu.Item>
							{#if !completed}
								<DropdownMenu.Item onclick={onTogglePause}>
									{#if paused}
										<Play /> Resume
									{:else}
										<Pause /> Pause
									{/if}
								</DropdownMenu.Item>
							{/if}
							<DropdownMenu.Separator />
							<DropdownMenu.Item variant="destructive" onclick={onDelete}>
								<Trash2 /> Delete
							</DropdownMenu.Item>
						{/if}
					</DropdownMenu.Content>
				</DropdownMenu.Root>
			{/if}
		</div>
	</div>
</div>
