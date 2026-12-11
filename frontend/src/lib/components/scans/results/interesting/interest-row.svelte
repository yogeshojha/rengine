<script lang="ts">
	import { REVEAL, rowTone } from '$lib/components/scans/results/table/columns';
	import NewBadge from '$lib/components/new-badge.svelte';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Sparkle from '@lucide/svelte/icons/sparkle';
	import X from '@lucide/svelte/icons/x';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import Hint from '$lib/components/hint.svelte';
	import TechIcon from '$lib/components/scans/results/tech-icon.svelte';
	import CopyButton from '$lib/components/copy-button.svelte';
	import { BAND_RAIL } from '$lib/config/interest';
	import { INTEREST_SOURCE, type InterestRow } from '$lib/types/interest';
	import { stopProp } from '$lib/utilities';
	import { httpStatusTextClass } from '$lib/utilities/scan-correlation';
	import SignalChip from './signal-chip.svelte';

	interface Props {
		row: InterestRow;
		rank: number;
		index: number;
		focused?: boolean;
		checked?: boolean;
		onCheck?: (row: InterestRow) => void;
		onOpen: (row: InterestRow) => void;
		onKind: (kind: string) => void;
		onDismiss?: (row: InterestRow) => void;
	}

	let {
		row,
		rank,
		index,
		focused = false,
		checked = false,
		onCheck,
		onOpen,
		onKind,
		onDismiss
	}: Props = $props();

	const MAX_CHIPS = 4;
	let lead = $derived(row.signals.find((s) => s.reason) ?? null);
	let chips = $derived(row.signals.slice(0, MAX_CHIPS));
	let rest = $derived(Math.max(0, row.signals.length - MAX_CHIPS));
	let statusTone = $derived(httpStatusTextClass(row.http_status));
</script>

<div
	class="group flex cursor-pointer items-start gap-3 px-4 py-3 transition-colors {rowTone(
		checked,
		focused
	)}"
	role="row"
	tabindex={0}
	data-interest-row-index={index}
	onclick={() => onOpen(row)}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen(row);
		}
	}}
>
	{#if onCheck}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<span role="cell" class="hidden h-5 shrink-0 items-center sm:flex" onclick={stopProp}>
			<Checkbox
				{checked}
				onCheckedChange={() => onCheck(row)}
				aria-label="Select {row.host}"
				class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
			/>
		</span>
	{/if}

	<span role="cell" class="flex h-5 shrink-0 items-center gap-2">
		<span class="h-4 w-0.5 rounded-full {BAND_RAIL[row.band] ?? 'bg-border'}"></span>
		<span class="w-5 text-right text-xs tabular-nums text-muted-foreground group-hover:hidden"
			>{rank}</span
		>
		<ArrowUpRight class="hidden size-3.5 w-5 text-primary group-hover:block" />
	</span>

	<div role="cell" class="flex min-w-0 flex-1 flex-col gap-1.5">
		<div class="flex flex-wrap items-center gap-x-2.5 gap-y-1">
			<span class="font-mono text-xs font-medium wrap-anywhere">{row.host}</span>
			{#if row.target_value}
				<span class="text-2xs text-muted-foreground">{row.target_value}</span>
			{/if}
			{#if row.http_status != null}
				<span class="text-2xs tabular-nums {statusTone}">{row.http_status}</span>
			{/if}
			{#if row.tech.length}
				<span class="flex items-center gap-1 text-xs text-muted-foreground">
					<TechIcon name={row.tech[0]} class="size-3" />
					{row.tech[0]}
				</span>
			{/if}
			{#if row.is_new}
				<NewBadge />
			{/if}
			<!-- svelte-ignore a11y_click_events_have_key_events -->
			<!-- svelte-ignore a11y_no_static_element_interactions -->
			<span
				class="inline-flex h-4 shrink-0 items-center opacity-0 group-hover:opacity-100 focus-within:opacity-100 [@media(hover:none)]:opacity-100"
				onclick={stopProp}
			>
				<CopyButton value={row.host} />
			</span>
		</div>

		{#if lead?.reason}
			<p class="max-w-[80ch] text-xs text-foreground/80">
				{#if lead.source === INTEREST_SOURCE.AI}
					<Sparkle class="mr-1 inline size-3 align-middle text-info" />
				{/if}{lead.reason}
			</p>
		{:else if row.page_title}
			<p class="line-clamp-2 max-w-[80ch] text-xs wrap-anywhere text-muted-foreground">
				{row.page_title}
			</p>
		{/if}

		<div class="flex flex-wrap items-center gap-1">
			{#each chips as signal (`${signal.source}:${signal.kind}:${signal.rule_id ?? ''}`)}
				<SignalChip {signal} onPick={onKind} />
			{/each}
			{#if rest > 0}
				<span class="rounded border border-border px-1.5 py-px text-2xs text-muted-foreground"
					>+{rest}</span
				>
			{/if}
			{#if row.asn_org}
				<span class="text-2xs text-muted-foreground">{row.asn_org}</span>
			{/if}
		</div>
	</div>

	<span
		role="cell"
		class="flex shrink-0 items-center gap-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 [@media(hover:none)]:opacity-100"
	>
		{#if onDismiss}
			<Hint text="Dismiss from this and later scans of this target">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon"
						class="size-7"
						onclick={(e) => {
							e.stopPropagation();
							onDismiss?.(row);
						}}
					>
						<X class="size-3.5" />
						<span class="sr-only">Dismiss {row.host}</span>
					</Button>
				{/snippet}
			</Hint>
		{/if}
	</span>
</div>
