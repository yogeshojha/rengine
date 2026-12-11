<script lang="ts">
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import ListTreeIcon from '@lucide/svelte/icons/list-tree';
	import LockIcon from '@lucide/svelte/icons/lock';
	import SendIcon from '@lucide/svelte/icons/send';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import Hint from '$lib/components/hint.svelte';
	import NewBadge from '$lib/components/new-badge.svelte';
	import StatusMark from '$lib/components/scans/results/endpoints/status-mark.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		REVEAL,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import RequestNotices from './request-notices.svelte';
	import { REQUEST_LEAD_COLUMNS } from './columns';
	import { SOURCE_TOOL_LABELS, changesState } from '$lib/config/connectors';
	import { stopProp } from '$lib/utilities';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { externalHref } from '$lib/utilities/links';
	import { formatCount } from '$lib/utilities/numbers';
	import type { Candidate } from '$lib/types/connector';

	interface Props {
		row: Candidate;
		columns: TableColumn[];
		/** the notice every row of the view carries */
		implied?: string | null;
		fresh?: boolean;
		active?: boolean;
		checked?: boolean;
		/** null hides the send control */
		sendLabel?: string | null;
		sending?: boolean;
		endpointsHref?: string | null;
		onCheck: () => void;
		onOpen: () => void;
		onSend: () => void;
		onHost: (host: string) => void;
	}

	let {
		row,
		columns,
		implied = null,
		fresh = false,
		active = false,
		checked = false,
		sendLabel = null,
		sending = false,
		endpointsHref = null,
		onCheck,
		onOpen,
		onSend,
		onHost
	}: Props = $props();

	const method = $derived(row.methods.join(' ') || 'GET');
	const writes = $derived(changesState(row.methods));
	const notices = $derived(row.notices.filter((notice) => notice !== implied));
	const unlisted = $derived(row.param_count - row.params.length);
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
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="hidden h-5 shrink-0 items-center sm:flex" onclick={stopProp}>
		<Checkbox
			{checked}
			onCheckedChange={onCheck}
			aria-label="Select {row.url}"
			class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
		/>
	</div>

	<div role="cell" class="{REQUEST_LEAD_COLUMNS[0].width} shrink-0">
		<StatusMark status={row.status_code} probed />
	</div>

	<div
		role="cell"
		class="flex min-w-0 flex-1 items-baseline gap-x-2 {REQUEST_LEAD_COLUMNS[1].width}"
	>
		<span
			class="shrink-0 font-mono text-xs leading-5 sm:min-w-[3.25rem] {writes
				? 'font-semibold'
				: 'text-muted-foreground'}"
		>
			{method}
		</span>
		<div class="min-w-0 flex-1">
			<div class="flex flex-wrap items-baseline gap-x-2 leading-5">
				<span class="font-mono text-sm wrap-anywhere">{row.path}</span>
				{#if row.params.length}
					<span class="font-mono text-xs wrap-anywhere text-primary">
						?{row.params.join('&')}{unlisted > 0 ? ` +${unlisted}` : ''}
					</span>
				{/if}
				{#if row.authenticated}
					<Hint text="Session present">
						{#snippet child(props)}
							<span {...props} class="flex h-5 shrink-0 items-center self-center">
								<LockIcon class="size-3 text-muted-foreground" aria-label="Session present" />
							</span>
						{/snippet}
					</Hint>
				{/if}
				{#if fresh}
					<NewBadge />
				{/if}
			</div>
			{#if notices.length || row.title}
				<div class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
					<RequestNotices {notices} />
					{#if row.title}
						<span class="min-w-0 text-xs wrap-anywhere text-muted-foreground">{row.title}</span>
					{/if}
				</div>
			{/if}
			<div class="mt-1 text-xs wrap-anywhere text-muted-foreground sm:hidden">
				{row.host} · {relativeTime(row.last_seen_at)}
			</div>
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'host'}
				<button
					type="button"
					class="hit-24 block w-full rounded-sm text-left text-xs wrap-anywhere hover:text-primary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
					onclick={(e) => {
						e.stopPropagation();
						onHost(row.host);
					}}
				>
					{row.host}
				</button>
			{:else if column.key === 'source'}
				<span class="text-xs text-muted-foreground">
					{SOURCE_TOOL_LABELS[row.source_tool] ?? row.source_tool}
				</span>
			{:else if column.key === 'hits'}
				{#if row.hits > 1}
					<span class="text-xs tabular-nums">{formatCount(row.hits)}</span>
				{/if}
			{:else if column.key === 'seen'}
				<Hint text={formatDateTime(row.last_seen_at)}>
					{#snippet child(props)}
						<span {...props} class="text-xs whitespace-nowrap text-muted-foreground">
							{relativeTime(row.last_seen_at)}
						</span>
					{/snippet}
				</Hint>
			{/if}
		</div>
	{/each}

	<div role="cell" class="{ACTIONS_PIN} {pinTone(active, false)}">
		<div class={ACTIONS_BODY}>
			{#if endpointsHref}
				<Hint text="Open in Endpoints">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
							aria-label="Open in Endpoints"
							href={endpointsHref}
							onclick={stopProp}
						>
							<ListTreeIcon class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
			<Hint text="Open in a new tab">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon"
						class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
						aria-label="Open in a new tab"
						href={externalHref(row.url)}
						target="_blank"
						rel="noopener noreferrer"
						onclick={stopProp}
					>
						<ExternalLinkIcon class="size-4" />
					</Button>
				{/snippet}
			</Hint>
			{#if sendLabel}
				<Hint text={sendLabel}>
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="size-7"
							aria-label={sendLabel}
							disabled={sending}
							onclick={(e) => {
								e.stopPropagation();
								onSend();
							}}
						>
							<SendIcon class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
		</div>
	</div>
</div>
