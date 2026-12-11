<script lang="ts">
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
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
	import { WORDLIST_LEAD_COLUMNS } from './columns';
	import { stopProp } from '$lib/utilities';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { formatBytes } from '$lib/utilities/format';
	import { formatCount } from '$lib/utilities/numbers';
	import {
		WORDLIST_KIND_LABELS,
		WORDLIST_ORIGIN_LABELS,
		WordlistOrigin,
		type Wordlist
	} from '$lib/types/wordlist';

	interface Props {
		item: Wordlist;
		columns: TableColumn[];
		/** the table carries a selection column */
		selectable?: boolean;
		checked?: boolean;
		active?: boolean;
		editable?: boolean;
		onCheck: () => void;
		onOpen: () => void;
		onRemove: () => void;
	}

	let {
		item,
		columns,
		selectable = false,
		checked = false,
		active = false,
		editable = false,
		onCheck,
		onOpen,
		onRemove
	}: Props = $props();

	const custom = $derived(item.origin !== WordlistOrigin.BUILTIN);
</script>

<div
	class="group flex items-start gap-3 border-b px-4 py-3 text-sm transition-colors last:border-b-0 {rowTone(
		active,
		false
	)}"
	role="row"
	tabindex="0"
	onclick={onOpen}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen();
		}
	}}
>
	{#if selectable}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div role="cell" class="hidden h-5 w-4 shrink-0 items-center sm:flex" onclick={stopProp}>
			{#if custom}
				<Checkbox
					{checked}
					onCheckedChange={onCheck}
					aria-label="Select {item.name}"
					class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
				/>
			{/if}
		</div>
	{/if}

	<div role="cell" class="min-w-0 flex-1 {WORDLIST_LEAD_COLUMNS[0].width}">
		<div class="flex flex-wrap items-baseline gap-x-2 leading-5">
			<span class="text-sm font-medium wrap-anywhere">{item.name}</span>
			<Hint text="Name used in a scan engine">
				{#snippet child(props)}
					<span {...props} class="font-mono text-xs wrap-anywhere text-muted-foreground">
						{item.slug}
					</span>
				{/snippet}
			</Hint>
		</div>
		{#if item.description}
			<p class="text-xs wrap-anywhere text-muted-foreground">{item.description}</p>
		{/if}
		<div class="mt-1 text-xs wrap-anywhere text-muted-foreground sm:hidden">
			{WORDLIST_KIND_LABELS[item.kind]} · {formatCount(item.words)} words · {formatBytes(
				item.bytes
			)}
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'kind'}
				<span class="text-xs leading-5">{WORDLIST_KIND_LABELS[item.kind]}</span>
			{:else if column.key === 'origin'}
				<span class="text-xs leading-5 {custom ? '' : 'text-muted-foreground'}">
					{WORDLIST_ORIGIN_LABELS[item.origin]}
				</span>
			{:else if column.key === 'words'}
				<span class="text-xs leading-5 tabular-nums">{formatCount(item.words)}</span>
			{:else if column.key === 'size'}
				<span class="text-xs leading-5 text-muted-foreground tabular-nums">
					{formatBytes(item.bytes)}
				</span>
			{:else if column.key === 'updated'}
				<Hint text={formatDateTime(item.updated_at)}>
					{#snippet child(props)}
						<span {...props} class="text-xs leading-5 whitespace-nowrap text-muted-foreground">
							{relativeTime(item.updated_at)}
						</span>
					{/snippet}
				</Hint>
			{/if}
		</div>
	{/each}

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{ACTIONS_PIN} {pinTone(active, false)}" onclick={stopProp}>
		<div class={ACTIONS_BODY}>
			{#if custom}
				<Hint text={editable ? 'Delete' : 'Editable by administrators'}>
					{#snippet child(props)}
						<span {...props} class="inline-flex">
							<Button
								variant="ghost"
								size="icon"
								class="size-7 text-muted-foreground transition-opacity hover:text-destructive {REVEAL}"
								aria-label="Delete {item.name}"
								disabled={!editable}
								onclick={onRemove}
							>
								<Trash2 class="size-4" />
							</Button>
						</span>
					{/snippet}
				</Hint>
			{/if}
		</div>
	</div>
</div>
