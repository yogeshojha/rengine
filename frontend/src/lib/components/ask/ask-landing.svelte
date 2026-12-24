<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import MessageSquare from '@lucide/svelte/icons/message-square';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import History from '@lucide/svelte/icons/history';
	import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import { PRODUCT_NAME } from '$lib/constants';
	import { surfaceSpec, SurfaceDimension } from '$lib/config/surface';
	import { Button } from '$lib/components/ui/button';
	import * as Alert from '$lib/components/ui/alert';
	import { cn } from '$lib/utils';
	import type { Project } from '$lib/types/project';
	import { scopeLabel } from './link-scope';
	import { FEATURED, orderStarters, starterDetail } from './starters';
	import AskWaves from './ask-waves.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import ScopeBar from '$lib/components/dashboard/scope-bar.svelte';
	import EstateComposer from './estate-composer.svelte';
	import ScanPicker from './scan-picker.svelte';
	import AskOff from './ask-off.svelte';
	import { blockHref } from './block-columns';
	import { relativeTime } from '$lib/utilities/dates';
	import type { TargetScope } from '$lib/utilities/surface-scope';
	import type { EstateStarter, EstateStarters, EstateStatus, EstateThread } from '$lib/types/ask';

	const RECENT = 4;

	interface Props {
		status: EstateStatus | null;
		statusError?: string | null;
		onRetryStatus?: () => void;
		starters: EstateStarters | null;
		startersLoading: boolean;
		startersFailed: boolean;
		onRetryStarters: () => void;
		recent: EstateThread[];
		project: Project | null;
		scope: TargetScope;
		scanId: string | null;
		intelligent: boolean;
		admin: boolean;
		busy: boolean;
		error: string;
		prefill?: string;
		onScope: (scope: TargetScope) => void;
		onScan: (id: string | null) => void;
		onIntelligent: (on: boolean) => void;
		onAsk: (text: string) => void;
		onStarter: (starter: EstateStarter) => void;
		onStop?: () => void;
		onOpen: (id: string) => void;
		onHistory: () => void;
	}

	let {
		status,
		statusError = null,
		onRetryStatus,
		starters,
		startersLoading,
		startersFailed,
		onRetryStarters,
		recent,
		project,
		scope,
		scanId,
		intelligent,
		admin,
		busy,
		error,
		prefill = '',
		onScope,
		onScan,
		onIntelligent,
		onAsk,
		onStarter,
		onStop,
		onOpen,
		onHistory
	}: Props = $props();

	let expanded = $state(false);
	let filtersOpen = $state(false);
	let scopeBar = $state<ScopeBar | null>(null);
	let scanPicker = $state<ScanPicker | null>(null);
	let activeFilters = $derived(
		[scope.targetIds?.length, scope.organizationId, scope.tagId, scanId].filter(Boolean).length
	);
	let filterLabel = $derived(
		activeFilters > 1
			? `${activeFilters} filters`
			: scanId
				? scanPicker?.selectionLabel()
				: scopeBar?.selectionLabel()
	);
	let targets = $derived(starters?.targets ?? (activeFilters ? null : project?.target_count));
	let questions = $derived(orderStarters(starters?.starters ?? []));
	let composer = $state<EstateComposer | null>(null);
	let available = $derived(status?.available ?? false);
	let offline = $derived(status !== null && !status.available);
	let unknown = $derived(status === null && !!statusError);
	let scopeValues = $derived(starters?.filtered ? starters.scope_values : null);

	$effect(() => {
		if (!available || !composer) return;
		if (prefill) composer.fill(prefill);
		else if (window.matchMedia('(pointer: fine)').matches) composer.focus();
	});
</script>

{#snippet filters()}
	<Button
		variant="outline"
		size="sm"
		class={cn(
			'min-w-0 max-w-full justify-self-start gap-1 text-xs has-[>svg]:px-2 @2xl/ask:hidden',
			activeFilters && 'border-primary/40 text-primary'
		)}
		aria-expanded={filtersOpen}
		disabled={busy}
		onclick={() => (filtersOpen = !filtersOpen)}
	>
		<SlidersHorizontal class="size-3.5" />
		<span class="truncate">{filterLabel || 'Filters'}</span>
		<ChevronDown class={cn('size-3', filtersOpen && 'rotate-180')} />
	</Button>
	<div
		inert={busy}
		class={cn(
			'filters order-last col-span-full min-w-0 flex-wrap items-center gap-2 @2xl/ask:order-none @2xl/ask:flex',
			filtersOpen ? 'flex' : 'hidden'
		)}
	>
		<ScopeBar
			bind:this={scopeBar}
			projectSlug={project?.slug ?? ''}
			{scope}
			known={[]}
			allLabel="All targets"
			onChange={onScope}
		/>
		<ScanPicker
			bind:this={scanPicker}
			projectId={project?.id ?? ''}
			{scope}
			selected={scanId}
			onChange={onScan}
		/>
	</div>
{/snippet}

<div class="landing mx-auto flex w-full max-w-[55rem] flex-col gap-6 pb-8 sm:gap-8">
	<div>
		<header class="relative isolate pb-5 sm:pb-6">
			<AskWaves />
			<h1 class="flex items-center gap-3 text-3xl font-semibold tracking-tighter sm:text-4xl">
				<Sparkles class="size-7 text-primary sm:size-8" /> Ask {PRODUCT_NAME}
			</h1>
			<p class="mt-2 flex min-w-0 items-center gap-2 text-sm text-muted-foreground">
				<span class="max-w-[48%] truncate sm:max-w-[32%]">{project?.name}</span>
				{#if targets != null}
					<span aria-hidden="true">·</span>
					<span>{formatCount(targets)} {targets === 1 ? 'target' : 'targets'}</span>
				{/if}
			</p>
		</header>
		<div class="ask-composer @container/ask">
			<EstateComposer
				bind:this={composer}
				hero
				{intelligent}
				{busy}
				sendable={available}
				disabled={busy || offline || unknown}
				placeholder={offline
					? 'Set up AI to ask questions'
					: (starters?.example ?? 'Ask about findings, changes or coverage…')}
				leading={filters}
				{onIntelligent}
				onSend={onAsk}
				{onStop}
			/>
		</div>
		{#if error}
			<Alert.Root class="mt-3" variant="destructive">
				<Alert.Title>No answer</Alert.Title>
				<Alert.Description>{error}</Alert.Description>
			</Alert.Root>
		{/if}
	</div>
	{#if unknown}
		<AskOff reason="AI status not loaded" detail={statusError} onRetry={onRetryStatus} />
	{:else if status && !available}
		<AskOff reason={status.off_reason ?? ''} code={status.off_code} {admin} />
	{/if}

	{#if startersFailed}
		<div class="flex items-center gap-2 text-sm text-muted-foreground" role="status">
			Couldn’t load suggestions.
			<Button size="sm" variant="link" onclick={onRetryStarters}>Retry</Button>
		</div>
	{:else if starters?.targets === 0 && available}
		<div class="flex flex-wrap items-center gap-x-3 text-sm text-muted-foreground">
			{#if activeFilters}
				No targets match these filters.
				<Button size="sm" variant="link" onclick={() => onScope({})}>Clear filters</Button>
			{:else}
				Questions about this project will appear here when scan results are available.
			{/if}
		</div>
	{:else if startersLoading || questions.length}
		<section aria-label="Suggested questions" aria-busy={startersLoading}>
			<div class="mb-3 flex h-8 items-center justify-between gap-2">
				<h2 class="text-base font-semibold tracking-tight">Suggested questions</h2>
				{#if questions.length > FEATURED}
					<Button
						variant="ghost"
						size="sm"
						class="text-xs text-muted-foreground"
						aria-expanded={expanded}
						onclick={() => (expanded = !expanded)}
					>
						{expanded ? 'Show fewer' : 'Show all ' + questions.length}
						<ChevronDown class={cn('size-3.5', expanded && 'rotate-180')} />
					</Button>
				{/if}
			</div>
			{#if startersLoading}
				<Skeleton class="h-60 rounded-xl" />
			{:else if starters}
				<div class="ask-rise divide-y overflow-hidden rounded-xl border bg-card">
					{#each questions.slice(0, expanded ? questions.length : FEATURED) as s (s.key)}
						{@const href = offline ? blockHref(s.dimension, s.query, scopeValues, scanId) : null}
						{@const spec = surfaceSpec(s.dimension)}
						{@const Icon = spec?.icon ?? Sparkles}
						{@const { warning, detail } = starterDetail(s, starters.targets)}
						<Button
							variant="ghost"
							class="group h-auto w-full justify-start gap-3 rounded-none px-3 py-4 text-left whitespace-normal hover:bg-muted/60 focus-visible:ring-inset sm:gap-4 sm:py-4.5 sm:has-[>svg]:px-5"
							href={href ?? undefined}
							disabled={busy || (!available && !href)}
							onclick={href ? undefined : () => onStarter(s)}
						>
							<span
								class={cn(
									'grid size-8 shrink-0 place-items-center rounded-lg sm:size-9',
									s.dimension === SurfaceDimension.VULNERABILITIES
										? 'bg-destructive/10 text-destructive'
										: s.dimension === SurfaceDimension.WEB_ASSETS
											? 'bg-info/10 text-info'
											: 'bg-warning/10 text-warning'
								)}
							>
								<Icon class="size-4 sm:size-5" />
							</span>
							<span class="flex min-w-0 flex-1 flex-col gap-1">
								<span class="font-semibold wrap-anywhere sm:text-base sm:tracking-tight"
									>{s.question}{s.question.endsWith('?') ? '' : '?'}</span
								>
								<span
									class="flex flex-wrap items-baseline gap-y-0.5 text-xs font-normal text-muted-foreground wrap-anywhere"
								>
									{#if warning}
										<span class="text-warning"
											><TriangleAlert class="mr-1 inline size-3 align-text-bottom" />{warning}</span
										>
										{#if detail}<span class="mx-1.5 hidden sm:inline">·</span>{/if}
									{/if}
									{#if detail || !warning}<span class="max-sm:basis-full"
											>{detail || spec?.label}</span
										>{/if}
								</span>
							</span>
							<span class="shrink-0 text-lg font-semibold tracking-tight tabular-nums sm:text-xl"
								>{formatCount(s.count)}{s.capped ? '+' : ''}<span class="sr-only">
									{s.count === 1 && !s.capped ? 'match' : 'matches'}</span
								></span
							>
							<ArrowUpRight
								class="hidden size-4 text-muted-foreground group-hover:text-primary sm:block"
							/>
						</Button>
					{/each}
				</div>
			{/if}
		</section>
	{/if}

	{#if recent.length}
		<section aria-label="Recent questions">
			<div class="flex items-center justify-between border-b pb-2">
				<h2 class="flex items-center gap-2 text-sm font-semibold">
					<History class="size-4" />Recent
				</h2>
				<Button size="sm" variant="ghost" class="text-xs text-primary" onclick={onHistory}
					>View history <ArrowRight class="size-3.5" /></Button
				>
			</div>
			<ul class="divide-y">
				{#each recent.slice(0, RECENT) as t (t.id)}
					<li>
						<button
							type="button"
							class="flex w-full items-center gap-3 rounded-lg px-1 py-3 text-left hover:bg-muted/60"
							onclick={() => onOpen(t.id)}
						>
							<MessageSquare class="size-3.5 shrink-0 text-muted-foreground" />
							<span class="flex min-w-0 flex-1 flex-col gap-1 sm:flex-row sm:items-center sm:gap-4">
								<span class="line-clamp-2 min-w-0 text-sm wrap-anywhere sm:flex-1">{t.title}</span>
								<span class="truncate text-xs text-muted-foreground sm:max-w-[35%]"
									>{scopeLabel(t.scope)}</span
								>
							</span>
							<span
								class="shrink-0 text-right text-xs text-muted-foreground tabular-nums sm:min-w-16"
								>{relativeTime(t.last_at)}</span
							>
						</button>
					</li>
				{/each}
			</ul>
		</section>
	{/if}
</div>

<style>
	.landing {
		padding-top: 2rem;
	}
	@media (min-width: 640px) {
		.landing {
			padding-top: clamp(0.75rem, 7vh - 1.5rem, 4.5rem);
		}
	}
	.filters > :global([data-slot='scope-bar']) {
		display: contents;
	}
	.filters :global([data-slot='scope-picker']) {
		max-width: 100%;
		min-width: 0;
		font-size: var(--text-xs);
	}
	.filters :global([data-slot='scope-picker'] > button[aria-haspopup]) {
		min-width: 0;
	}
</style>
