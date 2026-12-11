<script lang="ts">
	import PlusIcon from '@lucide/svelte/icons/plus';
	import XIcon from '@lucide/svelte/icons/x';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import Hint from '$lib/components/hint.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import { DOMAIN_LEAD_COLUMNS } from './columns';
	import { NOTICE_HELP, noticeBadge } from '$lib/config/connectors';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import type { DiscoveredDomain, TargetAdded } from '$lib/types/connector';

	interface Props {
		row: DiscoveredDomain;
		columns: TableColumn[];
		added?: TargetAdded | null;
		busy?: boolean;
		adding?: boolean;
		canDismiss?: boolean;
		canAdd?: boolean;
		onDismiss: () => void;
		onAdd: () => void;
	}

	let {
		row,
		columns,
		added = null,
		busy = false,
		adding = false,
		canDismiss = false,
		canAdd = false,
		onDismiss,
		onAdd
	}: Props = $props();

	const OUT_OF_SCOPE = 'out_of_scope';

	const unlisted = $derived(row.hostname_count - row.hostnames.length);
	const restated = $derived(row.hostnames.length === 1 && row.hostnames[0] === row.domain);
	const addable = $derived(canAdd && !row.out_of_scope);
</script>

<div
	class="group flex items-start gap-3 border-b px-4 py-3 text-sm transition-colors last:border-b-0 {rowTone(
		false,
		false
	)}"
	role="row"
>
	<div role="cell" class="min-w-0 flex-1 {DOMAIN_LEAD_COLUMNS[0].width}">
		<div class="flex flex-wrap items-center gap-x-2 gap-y-1 leading-5">
			<span class="font-mono text-sm wrap-anywhere">{row.domain}</span>
			{#if row.out_of_scope}
				<Hint text={NOTICE_HELP[OUT_OF_SCOPE]}>
					{#snippet child(props)}
						<span {...props} class="inline-flex">
							<Badge variant={noticeBadge(OUT_OF_SCOPE)} class="h-4 px-1.5 text-2xs">
								Out of scope{row.program ? ` for ${row.program}` : ''}
							</Badge>
						</span>
					{/snippet}
				</Hint>
			{/if}
			{#if added}
				<Badge variant="success" class="h-4 px-1.5 text-2xs">Target added</Badge>
				{#if added.attached}
					<span class="text-xs text-muted-foreground">
						{plural(added.attached, 'request')} attached
					</span>
				{/if}
			{/if}
		</div>
		{#if !restated}
			<div class="mt-1 font-mono text-xs wrap-anywhere text-muted-foreground">
				{row.hostnames.join(', ')}{#if unlisted > 0}<span class="ml-1 font-sans tabular-nums"
						>+{formatCount(unlisted)}</span
					>{/if}
			</div>
		{/if}
		<div class="mt-1 text-xs text-muted-foreground sm:hidden">
			{plural(row.hostname_count, 'host')} · {plural(row.requests, 'request')} · {relativeTime(
				row.last_seen_at
			)}
		</div>
		{#if !added && (canDismiss || addable)}
			<div class="mt-2 flex flex-wrap items-center gap-2 sm:hidden">
				{#if addable}
					<LoadingButton
						loading={adding}
						loadingLabel="Adding"
						disabled={busy}
						size="sm"
						class="h-7"
						onclick={onAdd}
					>
						<PlusIcon class="size-3.5" />
						Add as target
					</LoadingButton>
				{/if}
				{#if canDismiss}
					<Button variant="outline" size="sm" class="h-7" disabled={busy} onclick={onDismiss}>
						<XIcon class="size-3.5" />
						Dismiss
					</Button>
				{/if}
			</div>
		{/if}
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'reason'}
				<div class="min-w-0">
					<div class="text-xs leading-5">{row.reason_label}</div>
					<div class="text-xs text-muted-foreground">{row.reason_detail}</div>
				</div>
			{:else if column.key === 'hosts'}
				<span class="text-xs leading-5 tabular-nums">{formatCount(row.hostname_count)}</span>
			{:else if column.key === 'requests'}
				<span class="text-xs leading-5 tabular-nums">{formatCount(row.requests)}</span>
			{:else if column.key === 'first' || column.key === 'last'}
				{@const at = column.key === 'first' ? row.first_seen_at : row.last_seen_at}
				<Hint text={formatDateTime(at)}>
					{#snippet child(props)}
						<span {...props} class="text-xs leading-5 whitespace-nowrap text-muted-foreground">
							{relativeTime(at)}
						</span>
					{/snippet}
				</Hint>
			{/if}
		</div>
	{/each}

	<div role="cell" class="{ACTIONS_PIN} {pinTone(false, false)}">
		<div class={ACTIONS_BODY}>
			{#if !added}
				{#if canDismiss}
					<Hint text="Dismiss">
						{#snippet child(props)}
							<Button
								{...props}
								variant="ghost"
								size="icon"
								class="hidden size-7 sm:inline-flex"
								aria-label="Dismiss {row.domain}"
								disabled={busy}
								onclick={onDismiss}
							>
								<XIcon class="size-4" />
							</Button>
						{/snippet}
					</Hint>
				{/if}
				{#if addable}
					<Hint text="Add as target">
						{#snippet child(props)}
							<Button
								{...props}
								variant="ghost"
								size="icon"
								class="hidden size-7 sm:inline-flex"
								aria-label="Add {row.domain} as a target"
								disabled={busy}
								onclick={onAdd}
							>
								<PlusIcon class="size-4" />
							</Button>
						{/snippet}
					</Hint>
				{/if}
			{/if}
		</div>
	</div>
</div>
