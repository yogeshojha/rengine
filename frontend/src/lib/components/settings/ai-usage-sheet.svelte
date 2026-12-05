<script lang="ts">
	import { compactCount, formatCount } from '$lib/utilities/numbers';
	import { untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import RotateCwIcon from '@lucide/svelte/icons/rotate-cw';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as Sheet from '$lib/components/ui/sheet/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import Hint from '$lib/components/hint.svelte';
	import OutcomeMark from '$lib/components/outcome-mark.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import Stat from '$lib/components/stat.svelte';
	import SettingRow from './setting-row.svelte';
	import { BODY_ROW, CALL_COL, HEAD_ROW, USAGE_COL } from './columns';
	import { ai } from '$lib/stores/ai.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import {
		CALLS_PAGE,
		RECENT_CALLS,
		cacheHint,
		callCursor,
		costHint,
		costShare,
		formatCallCost,
		formatCost,
		unpricedLabel
	} from '$lib/config/ai';
	import { formatDateTime, formatShortDate, relativeTime } from '$lib/utilities/dates';
	import { formatMilliseconds } from '$lib/utilities/format';
	import { cn } from '$lib/utils';
	import type { AiCall } from '$lib/types/ai';

	interface Props {
		open: boolean;
	}

	let { open = $bindable() }: Props = $props();

	let calls = $state<AiCall[] | null>(null);
	let callsFailed = $state(false);
	let callsError = $state<string | undefined>(undefined);
	let hasMore = $state(false);
	let loadingMore = $state(false);
	let generation = 0;
	let clearOpen = $state(false);
	let clearing = $state(false);

	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	const status = $derived(ai.status);
	const usage = $derived(status?.usage ?? null);
	const cached = $derived(status?.cached_narratives ?? 0);
	const features = $derived(
		[...(usage?.by_feature ?? [])].sort(
			(a, b) => (b.cost_usd ?? -1) - (a.cost_usd ?? -1) || b.calls - a.calls
		)
	);
	const totals = $derived.by(() => {
		let input = 0;
		let output = 0;
		let fromCache = 0;
		for (const f of usage?.by_feature ?? []) {
			input += f.input_tokens;
			output += f.output_tokens;
			fromCache += f.cached;
		}
		return { input, output, fromCache };
	});

	const HEAD = cn(HEAD_ROW, 'px-5');
	const ROW = cn(BODY_ROW, 'items-start px-5 text-sm');
	const QUIET = 'text-muted-foreground';

	function loadCalls() {
		const mine = ++generation;
		calls = null;
		callsFailed = false;
		callsError = undefined;
		hasMore = false;
		ai.calls(RECENT_CALLS)
			.then((page) => {
				if (mine !== generation) return;
				calls = page.items;
				hasMore = page.has_more;
			})
			.catch((e) => {
				if (mine !== generation) return;
				callsFailed = true;
				callsError = e instanceof Error ? e.message : undefined;
				calls = [];
			});
	}

	$effect(() => {
		if (!open) return;
		untrack(() => {
			void ai.refreshStatus();
			loadCalls();
		});
	});

	async function showMore() {
		const last = calls?.at(-1);
		if (!last) return;
		const mine = generation;
		loadingMore = true;
		try {
			const page = await ai.calls(CALLS_PAGE, callCursor(last));
			if (mine !== generation) return;
			calls = [...(calls ?? []), ...page.items];
			hasMore = page.has_more;
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Calls not loaded');
		} finally {
			loadingMore = false;
		}
	}

	function featureLabel(feature: string): string {
		return usage?.by_feature.find((f) => f.feature === feature)?.label ?? feature;
	}

	function providerLabel(provider: string): string {
		return ai.provider(provider)?.label ?? provider;
	}

	async function clearCache() {
		clearing = true;
		try {
			const removed = await ai.clearCache();
			if (removed === null) return;
			toast.success(`${formatCount(removed)} cached narratives removed`);
			clearOpen = false;
		} finally {
			clearing = false;
		}
	}
</script>

<Sheet.Root bind:open>
	<Sheet.Content size="xl" side="right" class="flex flex-col gap-0 p-0">
		<Sheet.Header class="border-b px-5 py-4 pr-12">
			<Sheet.Title>Usage</Sheet.Title>
			{#if usage?.since}
				<Sheet.Description class="tabular-nums">
					Since {formatShortDate(usage.since)}
				</Sheet.Description>
			{/if}
		</Sheet.Header>

		<ScrollArea class="min-h-0 flex-1">
			<div class="flex flex-col">
				{#if usage?.calls}
					<div class="grid grid-cols-2 gap-x-6 gap-y-4 border-b px-5 py-4 sm:grid-cols-4">
						<Stat
							label="Cost"
							size="sm"
							value={formatCost(usage.cost_usd)}
							caption={unpricedLabel(usage.unpriced)}
						/>
						<Stat
							label="Calls"
							size="sm"
							value={usage.calls}
							caption={totals.fromCache ? `${formatCount(totals.fromCache)} from cache` : null}
						/>
						<Stat label="Failed" size="sm" value={usage.failed} tone="text-destructive" />
						<Stat
							label="Tokens"
							size="sm"
							value={compactCount(totals.input + totals.output)}
							caption="{compactCount(totals.input)} in, {compactCount(totals.output)} out"
						/>
					</div>
				{/if}

				<section class="flex flex-col">
					<div class="px-5 pt-5 pb-2"><SectionHead title="By feature" /></div>
					{#if features.length}
						<div
							class="@container/usage w-full border-t"
							role="table"
							aria-label="Usage by feature"
						>
							<div class={HEAD} role="row">
								<div class={USAGE_COL.feature} role="columnheader">Feature</div>
								<div class={USAGE_COL.calls} role="columnheader">Calls</div>
								<div class={USAGE_COL.cached} role="columnheader">Cached</div>
								<div class={USAGE_COL.failed} role="columnheader">Failed</div>
								<div class={USAGE_COL.input} role="columnheader">Input tokens</div>
								<div class={USAGE_COL.output} role="columnheader">Output tokens</div>
								<div class={USAGE_COL.cost} role="columnheader">Cost</div>
							</div>
							{#each features as f (f.feature)}
								{@const share = costShare(f.cost_usd, usage?.cost_usd ?? null)}
								<div class={ROW} role="row">
									<div class={USAGE_COL.feature} role="cell">
										<div class="leading-5">{f.label}</div>
										{#if share > 0}
											<div
												class="mt-1.5 h-1 w-full max-w-56 overflow-hidden rounded-full bg-muted"
												role="img"
												aria-label="{Math.round(share)}% of cost"
											>
												<span class="block h-full bg-series" style="width:{share}%"></span>
											</div>
										{/if}
									</div>
									<div class="{USAGE_COL.calls} leading-5 tabular-nums" role="cell">
										{formatCount(f.calls)}
									</div>
									<div
										class="{USAGE_COL.cached} leading-5 tabular-nums {f.cached ? '' : QUIET}"
										role="cell"
									>
										{formatCount(f.cached)}
									</div>
									<div
										class="{USAGE_COL.failed} leading-5 tabular-nums {f.failed
											? 'text-destructive'
											: QUIET}"
										role="cell"
									>
										{formatCount(f.failed)}
									</div>
									<Hint text={cacheHint(f.cache_read_tokens, f.cache_write_tokens)}>
										{#snippet child(props)}
											<div {...props} class="{USAGE_COL.input} leading-5 tabular-nums" role="cell">
												{formatCount(f.input_tokens)}
											</div>
										{/snippet}
									</Hint>
									<div class="{USAGE_COL.output} leading-5 tabular-nums" role="cell">
										{formatCount(f.output_tokens)}
									</div>
									<div class={USAGE_COL.cost} role="cell">
										<div class="leading-5 tabular-nums">{formatCost(f.cost_usd)}</div>
										{#if f.unpriced}
											<div class="text-2xs {QUIET}">{unpricedLabel(f.unpriced)}</div>
										{/if}
									</div>
								</div>
							{/each}
						</div>
					{:else}
						<p class="px-5 pb-2 text-sm text-muted-foreground">No calls</p>
					{/if}
				</section>

				<section class="flex flex-col border-t">
					<div class="px-5 pt-5 pb-2"><SectionHead title="Recent calls" /></div>
					{#if callsFailed}
						<div class="px-5 pb-4">
							<EmptyState
								compact
								icon={TriangleAlertIcon}
								title="Calls not loaded"
								description={callsError}
							>
								<Button variant="outline" size="sm" onclick={() => loadCalls()}>
									<RotateCwIcon class="size-3.5" />
									Retry
								</Button>
							</EmptyState>
						</div>
					{:else if calls === null}
						<div class="flex flex-col gap-2 px-5 pb-4">
							<Skeleton class="h-10 w-full" />
							<Skeleton class="h-10 w-full" />
							<Skeleton class="h-10 w-full" />
						</div>
					{:else if calls.length}
						<div class="@container/calls w-full border-t" role="table" aria-label="Recent calls">
							<div class={HEAD} role="row">
								<div class={CALL_COL.when} role="columnheader">When</div>
								<div class={CALL_COL.mark} role="columnheader">
									<span class="sr-only">Outcome</span>
								</div>
								<div class={CALL_COL.call} role="columnheader">Call</div>
								<div class={CALL_COL.input} role="columnheader">Input tokens</div>
								<div class={CALL_COL.output} role="columnheader">Output tokens</div>
								<div class={CALL_COL.duration} role="columnheader">Time</div>
								<div class={CALL_COL.cost} role="columnheader">Cost</div>
							</div>
							{#each calls as call (call.id)}
								{@const spent = !call.cached}
								<div class={ROW} role="row">
									<Hint text={formatDateTime(call.at)}>
										{#snippet child(props)}
											<div
												{...props}
												class="{CALL_COL.when} text-xs leading-5 whitespace-nowrap tabular-nums {QUIET}"
												role="cell"
											>
												{relativeTime(call.at)}
											</div>
										{/snippet}
									</Hint>
									<div class={CALL_COL.mark} role="cell">
										<OutcomeMark
											outcome={!call.ok ? 'failed' : call.cached ? 'hollow' : 'done'}
											label={!call.ok
												? 'Failed'
												: call.cached
													? 'Answered from cache'
													: 'Completed'}
										/>
									</div>
									<div class={CALL_COL.call} role="cell">
										<div class="leading-5">{featureLabel(call.feature)}</div>
										<div class="font-mono text-2xs wrap-anywhere {QUIET}">{call.model}</div>
										{#if spent}
											<div class="text-xs tabular-nums @xl/calls:hidden {QUIET}">
												{formatCount(call.input_tokens)} in, {formatCount(call.output_tokens)} out{call.latency_ms
													? `, ${formatMilliseconds(call.latency_ms)}`
													: ''}
											</div>
										{/if}
										{#if !call.ok}
											<p class="mt-0.5 text-xs wrap-anywhere text-destructive">
												{call.error ?? 'Failed'}
											</p>
										{/if}
									</div>
									<Hint text={cacheHint(call.cache_read_tokens, call.cache_write_tokens)}>
										{#snippet child(props)}
											<div {...props} class={CALL_COL.input} role="cell">
												<div class="leading-5 tabular-nums {call.input_tokens ? '' : QUIET}">
													{spent ? formatCount(call.input_tokens) : '—'}
												</div>
												{#if call.cache_read_tokens}
													<div class="text-2xs tabular-nums {QUIET}">
														{formatCount(call.cache_read_tokens)} from cache
													</div>
												{/if}
											</div>
										{/snippet}
									</Hint>
									<div
										class="{CALL_COL.output} leading-5 tabular-nums {call.output_tokens
											? ''
											: QUIET}"
										role="cell"
									>
										{spent ? formatCount(call.output_tokens) : '—'}
									</div>
									<div class="{CALL_COL.duration} leading-5 tabular-nums {QUIET}" role="cell">
										{spent && call.latency_ms ? formatMilliseconds(call.latency_ms) : '—'}
									</div>
									<div class="{CALL_COL.cost} leading-5" role="cell">
										{#if call.cached}
											<span class="text-xs {QUIET}">Cached</span>
										{:else if call.cost_usd === null}
											<span class="text-xs {QUIET}">Unpriced</span>
										{:else}
											<Hint text={costHint(call, providerLabel(call.provider))}>
												{#snippet child(props)}
													<span {...props} class="tabular-nums {call.cost_usd ? '' : QUIET}">
														{formatCallCost(call.cost_usd ?? 0)}
													</span>
												{/snippet}
											</Hint>
										{/if}
									</div>
								</div>
							{/each}
						</div>
						{#if hasMore}
							<div class="border-t px-5 py-2.5">
								<LoadingButton
									variant="ghost"
									size="sm"
									loading={loadingMore}
									loadingLabel="Loading"
									onclick={() => showMore()}
								>
									Show more
								</LoadingButton>
							</div>
						{/if}
					{:else}
						<p class="px-5 pb-4 text-sm text-muted-foreground">No calls</p>
					{/if}
				</section>

				{#if isAdmin}
					<SettingRow label="Cached narratives" class="border-t border-border px-5">
						<span class="text-sm tabular-nums">{formatCount(cached)}</span>
						<Button
							variant="outline"
							size="sm"
							disabled={!cached}
							onclick={() => (clearOpen = true)}
						>
							Clear
						</Button>
					</SettingRow>
				{/if}
			</div>
		</ScrollArea>
	</Sheet.Content>
</Sheet.Root>

<ConfirmDialog
	open={clearOpen}
	title="Clear cached narratives"
	description={`${formatCount(cached)} cached narratives are removed.`}
	confirmLabel="Clear"
	loadingLabel="Clearing"
	destructive
	loading={clearing}
	onOpenChange={(value) => {
		if (!value) clearOpen = false;
	}}
	onConfirm={clearCache}
/>
