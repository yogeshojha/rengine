<script lang="ts">
	import Copy from '@lucide/svelte/icons/copy';
	import Download from '@lucide/svelte/icons/download';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import Play from '@lucide/svelte/icons/play';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import Hint from '$lib/components/hint.svelte';
	import UsageCell from '$lib/components/engines/usage-cell.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		REVEAL,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import { ENGINE_LEAD_COLUMNS } from './columns';
	import FootprintMeter from './footprint-meter.svelte';
	import { Feature } from '$lib/config/features';
	import { stopProp } from '$lib/utilities';
	import { summarize } from '$lib/utilities/engine-summary';
	import { may } from '$lib/utilities/features';
	import { CAPABILITY } from '$lib/utilities/launch-plan';
	import { plural } from '$lib/utilities/strings';
	import { INTENSITY_LABELS, PASSIVE_INTENSITY } from '$lib/types/scan-engine';
	import type { ScanEngine, StageCatalogEntry } from '$lib/types/scan-engine';

	interface Props {
		engine: ScanEngine;
		stages: StageCatalogEntry[];
		columns: TableColumn[];
		/** the table carries a selection column */
		selectable?: boolean;
		checked?: boolean;
		onCheck: () => void;
		onEdit: () => void;
		onRun: () => void;
		onDuplicate: () => void;
		onExport: () => void;
		onDelete: () => void;
	}

	let {
		engine,
		stages,
		columns,
		selectable = false,
		checked = false,
		onCheck,
		onEdit,
		onRun,
		onDuplicate,
		onExport,
		onDelete
	}: Props = $props();

	const AGGRESSIVE = 'aggressive';
	const MAX_CAPABILITIES = 4;
	const summary = $derived(summarize(engine.stages ?? {}, stages, engine.intensity));
	const intensity = $derived(INTENSITY_LABELS[engine.intensity] ?? engine.intensity);
	const running = $derived(
		stages.filter((stage) => {
			const on =
				stage.always_on || (engine.stages?.[stage.name]?.enabled ?? stage.defaults.enabled);
			if (!on) return false;
			const passive = engine.intensity === PASSIVE_INTENSITY;
			return !(passive && stage.touches_target && !stage.passive_capable);
		})
	);
	const capabilities = $derived(
		running.filter((stage) => stage.role === CAPABILITY).map((stage) => stage.title)
	);
	const shown = $derived(capabilities.slice(0, MAX_CAPABILITIES));
	const keyNames = $derived([
		...new Set(running.filter((s) => s.api_keys.length).flatMap((s) => s.api_key_names))
	]);
	const editable = $derived(may(Feature.SCAN_SETUP));
</script>

<div
	class="group flex items-start gap-3 border-b px-4 py-3 text-sm transition-colors last:border-b-0 {rowTone(
		checked,
		false
	)}"
	role="row"
	tabindex="0"
	onclick={onEdit}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onEdit();
		}
	}}
>
	{#if selectable}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div role="cell" class="hidden h-5 w-4 shrink-0 items-center sm:flex" onclick={stopProp}>
			{#if !engine.builtin}
				<Checkbox
					{checked}
					onCheckedChange={onCheck}
					aria-label="Select {engine.name}"
					class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
				/>
			{/if}
		</div>
	{/if}

	<div role="cell" class="min-w-0 flex-1 {ENGINE_LEAD_COLUMNS[0].width}">
		<div class="flex flex-wrap items-center gap-x-2 gap-y-0.5 leading-5">
			<span class="text-sm font-medium wrap-anywhere">{engine.name}</span>
			{#if engine.builtin}
				<Badge variant="outline" class="h-4 px-1.5 text-2xs">Built in</Badge>
			{/if}
		</div>
		{#if engine.description}
			<p class="text-xs leading-5 wrap-anywhere text-muted-foreground">{engine.description}</p>
		{/if}
		<div
			class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground sm:hidden"
		>
			<span>{intensity}</span>
			<FootprintMeter footprint={summary.footprint} requestsPerSecond={summary.requestsPerSecond} />
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'intensity'}
				<span class="text-xs leading-5 {engine.intensity === AGGRESSIVE ? 'text-warning' : ''}">
					{intensity}
				</span>
			{:else if column.key === 'stages'}
				<div class="min-w-0 text-xs leading-5">
					<div class="wrap-anywhere">
						{#if shown.length}
							{shown.join(', ')}
							{#if capabilities.length > shown.length}
								<Hint text={capabilities.slice(shown.length).join(', ')}>
									{#snippet child(props)}
										<span {...props} class="text-muted-foreground tabular-nums">
											+{capabilities.length - shown.length}
										</span>
									{/snippet}
								</Hint>
							{/if}
						{:else}
							<span class="text-muted-foreground">Support stages only</span>
						{/if}
					</div>
					<div class="text-2xs text-muted-foreground tabular-nums">
						{running.length} of {plural(stages.length, 'stage')}
						{#if keyNames.length}
							·
							<Hint text={keyNames.join(', ')}>
								{#snippet child(props)}
									<span {...props}>{plural(keyNames.length, 'API key')}</span>
								{/snippet}
							</Hint>
						{/if}
					</div>
				</div>
			{:else if column.key === 'footprint'}
				<span class="flex h-5 items-center">
					<FootprintMeter
						footprint={summary.footprint}
						requestsPerSecond={summary.requestsPerSecond}
					/>
				</span>
			{:else if column.key === 'usage'}
				<UsageCell
					scans={engine.usage?.scans ?? 0}
					schedules={engine.usage?.schedules ?? 0}
					lastUsedAt={engine.last_used_at}
				/>
			{/if}
		</div>
	{/each}

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{ACTIONS_PIN} {pinTone(checked, false)}" onclick={stopProp}>
		<div class={ACTIONS_BODY}>
			<Hint text="Run a scan with this engine">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon"
						class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
						aria-label="Run a scan with {engine.name}"
						onclick={onRun}
					>
						<Play class="size-4" />
					</Button>
				{/snippet}
			</Hint>
			<DropdownMenu.Root>
				<DropdownMenu.Trigger>
					{#snippet child({ props })}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="size-7"
							aria-label="Actions for {engine.name}"
						>
							<Ellipsis class="size-4" />
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end" class="w-44">
					<DropdownMenu.Item onclick={onRun}>
						<Play /> Run scan
					</DropdownMenu.Item>
					{#if editable}
						<DropdownMenu.Item onclick={onDuplicate}>
							<Copy /> Duplicate
						</DropdownMenu.Item>
					{/if}
					<DropdownMenu.Item onclick={onExport}>
						<Download /> Export YAML
					</DropdownMenu.Item>
					{#if !engine.builtin && editable}
						<DropdownMenu.Separator />
						<DropdownMenu.Item variant="destructive" onclick={onDelete}>
							<Trash2 /> Delete
						</DropdownMenu.Item>
					{/if}
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		</div>
	</div>
</div>
