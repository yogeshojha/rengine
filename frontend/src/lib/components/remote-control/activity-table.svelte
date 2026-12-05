<script lang="ts">
	import { BODY_ROW, HEAD_ROW } from '$lib/components/settings/columns';
	import ActivityIcon from '@lucide/svelte/icons/activity';
	import EmptyState from '$lib/components/empty-state.svelte';
	import Hint from '$lib/components/hint.svelte';
	import OutcomeMark from '$lib/components/outcome-mark.svelte';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { formatMilliseconds } from '$lib/utilities/format';
	import { formatCount } from '$lib/utilities/numbers';
	import { cn } from '$lib/utils';
	import {
		chatName,
		commandFor,
		type ChannelCall,
		type ChannelCommand
	} from '$lib/types/remote-control';
	import { CALL_COL } from './columns';

	interface Props {
		calls: ChannelCall[];
		commands: ChannelCommand[];
	}

	let { calls, commands }: Props = $props();

	let failedOnly = $state(false);

	const failed = $derived(calls.filter((c) => !c.ok));
	const rows = $derived(failedOnly ? failed : calls);
	const FILTER =
		'inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none';
	const ROW = cn(BODY_ROW, 'items-start');
</script>

{#if !calls.length}
	<div class="px-4 py-10">
		<EmptyState compact icon={ActivityIcon} title="No commands" />
	</div>
{:else}
	<div class="flex items-center gap-1.5 border-b px-4 py-2.5">
		{#each [{ on: false, label: 'All', n: calls.length }, { on: true, label: 'Failed', n: failed.length }] as f (f.label)}
			<button
				type="button"
				class="{FILTER} {failedOnly === f.on
					? 'border-foreground/40 bg-muted'
					: 'border-border hover:border-foreground/30'}"
				aria-pressed={failedOnly === f.on}
				onclick={() => (failedOnly = f.on)}
			>
				<span class="text-muted-foreground">{f.label}</span>
				<span class="font-semibold tabular-nums {f.on && f.n ? 'text-destructive' : ''}"
					>{formatCount(f.n)}</span
				>
			</button>
		{/each}
	</div>

	<div class="@container/calls w-full" role="table" aria-label="Commands">
		<div class={HEAD_ROW} role="row">
			<div class={CALL_COL.time} role="columnheader">When</div>
			<div class={CALL_COL.mark} role="columnheader"><span class="sr-only">Outcome</span></div>
			<div class={CALL_COL.command} role="columnheader">Command</div>
			<div class={CALL_COL.chat} role="columnheader">Chat</div>
			<div class={CALL_COL.duration} role="columnheader">Time</div>
		</div>
		{#each rows as call, i (call.at + call.tool + i)}
			<div class={ROW} role="row">
				<Hint text={formatDateTime(call.at)}>
					{#snippet child(props)}
						<div
							{...props}
							class="{CALL_COL.time} text-xs leading-5 whitespace-nowrap text-muted-foreground tabular-nums"
							role="cell"
						>
							{relativeTime(call.at)}
						</div>
					{/snippet}
				</Hint>
				<div class={CALL_COL.mark} role="cell">
					<OutcomeMark
						outcome={call.ok ? 'done' : 'failed'}
						label={call.ok ? 'Completed' : 'Failed'}
					/>
				</div>
				<div class={CALL_COL.command} role="cell">
					<div class="font-mono text-xs leading-5 wrap-anywhere">
						{call.command ?? `/${commandFor(call.tool, commands)}`}
					</div>
					{#if !call.ok}
						<div class="text-xs leading-5 wrap-anywhere text-destructive">
							{call.detail ?? 'Failed'}
						</div>
					{/if}
					<div class="text-xs leading-5 wrap-anywhere text-muted-foreground @xl/calls:hidden">
						{chatName(call.token_name)}
					</div>
				</div>
				<div class="{CALL_COL.chat} text-sm leading-5 wrap-anywhere" role="cell">
					{chatName(call.token_name)}
				</div>
				<div
					class="{CALL_COL.duration} text-xs leading-5 text-muted-foreground tabular-nums"
					role="cell"
				>
					{call.ok ? formatMilliseconds(call.duration_ms) : ''}
				</div>
			</div>
		{/each}
	</div>
{/if}
