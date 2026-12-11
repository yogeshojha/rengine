<script lang="ts">
	import Copy from '@lucide/svelte/icons/copy';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import Play from '@lucide/svelte/icons/play';
	import Trash2 from '@lucide/svelte/icons/trash-2';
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
	import { CONTEXT_COLUMN_FACETS, CONTEXT_LEAD_COLUMNS } from './columns';
	import { contextFacets, facetLine } from './context-summary';
	import { Feature } from '$lib/config/features';
	import { stopProp } from '$lib/utilities';
	import { may } from '$lib/utilities/features';
	import type { ScanContextRead } from '$lib/types/scan-context';

	interface Props {
		context: ScanContextRead;
		columns: TableColumn[];
		proxyName?: string | null;
		/** the table carries a selection column */
		selectable?: boolean;
		checked?: boolean;
		onCheck: () => void;
		onEdit: () => void;
		onRun: () => void;
		onDuplicate: () => void;
		onDelete: () => void;
	}

	let {
		context,
		columns,
		proxyName = null,
		selectable = false,
		checked = false,
		onCheck,
		onEdit,
		onRun,
		onDuplicate,
		onDelete
	}: Props = $props();

	const facets = $derived(contextFacets(context, proxyName));
	const overrides = $derived(
		facets.filter((facet) => facet.set && !CONTEXT_COLUMN_FACETS.includes(facet.key))
	);
	const facet = (key: string) => facets.find((f) => f.key === key);
</script>

{#snippet own(key: string)}
	{@const f = facet(key)}
	{#if f}
		<span class="text-xs leading-5 wrap-anywhere {f.set ? '' : 'text-muted-foreground'}">
			{f.value}
		</span>
	{/if}
{/snippet}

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
			<Checkbox
				{checked}
				onCheckedChange={onCheck}
				aria-label="Select {context.name}"
				class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
			/>
		</div>
	{/if}

	<div role="cell" class="min-w-0 flex-1 {CONTEXT_LEAD_COLUMNS[0].width}">
		<div class="text-sm leading-5 font-medium wrap-anywhere">{context.name}</div>
		{#if context.description}
			<p class="text-xs leading-5 wrap-anywhere text-muted-foreground">{context.description}</p>
		{/if}
		<div class="mt-1 text-xs wrap-anywhere text-muted-foreground sm:hidden">
			{facetLine(context, proxyName)}
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'auth' || column.key === 'proxy'}
				{@render own(column.key)}
			{:else if column.key === 'overrides'}
				{#if overrides.length}
					<dl class="grid min-w-0 grid-cols-[3.75rem_minmax(0,1fr)] gap-x-2 text-xs leading-5">
						{#each overrides as item (item.key)}
							<dt class="text-muted-foreground">{item.label}</dt>
							<dd class="min-w-0 wrap-anywhere">{item.value}</dd>
						{/each}
					</dl>
				{:else}
					<span class="text-xs leading-5 text-muted-foreground">None</span>
				{/if}
			{:else if column.key === 'usage'}
				<UsageCell
					scans={context.usage?.scans ?? 0}
					schedules={context.usage?.schedules ?? 0}
					lastUsedAt={context.last_used_at}
				/>
			{/if}
		</div>
	{/each}

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{ACTIONS_PIN} {pinTone(checked, false)}" onclick={stopProp}>
		<div class={ACTIONS_BODY}>
			<Hint text="Run a scan with this context">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon"
						class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
						aria-label="Run a scan with {context.name}"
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
							aria-label="Actions for {context.name}"
						>
							<Ellipsis class="size-4" />
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end" class="w-44">
					<DropdownMenu.Item onclick={onRun}>
						<Play /> Run scan
					</DropdownMenu.Item>
					{#if may(Feature.SCAN_SETUP)}
						<DropdownMenu.Item onclick={onDuplicate}>
							<Copy /> Duplicate
						</DropdownMenu.Item>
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
