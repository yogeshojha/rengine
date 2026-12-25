<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import History from '@lucide/svelte/icons/history';
	import Minus from '@lucide/svelte/icons/minus';
	import Plus from '@lucide/svelte/icons/plus';
	import BuildBadge from './build-badge.svelte';
	import Hint from '$lib/components/hint.svelte';
	import PlatformIcon from '$lib/components/icons/platform-icon.svelte';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import { PLATFORM } from '$lib/config/mobile-apps';
	import { ROUTES } from '$lib/config/routes';
	import type { ChangedApp, MobileAppsReport } from '$lib/types/mobile-apps';
	import { formatDateTime, formatShortDate, relativeTime } from '$lib/utilities/dates';
	import { safeHref } from '$lib/utilities/links';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		report: MobileAppsReport;
	}

	let { report }: Props = $props();

	const INLINE_LIMIT = 5;
	const PAGE_SIZE = 10;
	let expanded = $state<string | null>(null);
	let page = $state(0);

	function toggle(id: string) {
		expanded = expanded === id ? null : id;
		page = 0;
	}
</script>

{#snippet row(app: ChangedApp, added: boolean)}
	<li class="flex min-w-0 items-center gap-2 text-xs">
		<span
			class="flex size-5 shrink-0 items-center justify-center {added
				? 'text-foreground'
				: 'text-muted-foreground'}"
		>
			{#if added}
				<Plus class="size-3.5" strokeWidth={1.75} aria-label="Added" />
			{:else}
				<Minus class="size-3.5" strokeWidth={1.75} aria-label="Removed" />
			{/if}
		</span>
		<Hint text={PLATFORM[app.platform].label}>
			{#snippet child(props)}
				<span {...props} class="flex h-5 shrink-0 items-center text-muted-foreground">
					<PlatformIcon platform={app.platform} />
				</span>
			{/snippet}
		</Hint>
		<span
			class="min-w-0 font-mono wrap-anywhere {added ? '' : 'text-muted-foreground line-through'}"
		>
			{app.app_id}
		</span>
		{#if added}
			<BuildBadge build={app.build} />
		{/if}
		{#if app.hosts.length}
			<span
				class="ml-auto hidden min-w-0 shrink truncate font-mono text-muted-foreground sm:inline"
			>
				{app.hosts[0]}
			</span>
		{/if}
	</li>
{/snippet}

<section class="overflow-hidden rounded-xl border bg-card">
	<div class="px-4 pt-3.5 pb-3">
		<SectionHead title="Changes" icon={History} count={report.changes.length} />
	</div>
	<ul aria-label="Changes" class="border-t">
		{#each report.changes as change (change.id)}
			{@const total = change.added.length + change.removed.length}
			{@const open = expanded === change.id}
			<li
				class="grid grid-cols-1 gap-x-4 gap-y-2 border-b px-4 py-3 last:border-b-0 sm:grid-cols-[7.5rem_minmax(0,1fr)]"
			>
				<div class="flex flex-col gap-0.5">
					<Hint text={formatDateTime(change.checked_at)}>
						{#snippet child(props)}
							<span {...props} class="flex w-fit flex-col gap-0.5">
								<span class="text-sm font-medium">{formatShortDate(change.checked_at)}</span>
								<span class="text-2xs text-muted-foreground">
									{relativeTime(change.checked_at)}
								</span>
							</span>
						{/snippet}
					</Hint>
					{#if change.scan_id}
						<a
							href={safeHref(ROUTES.scan(change.scan_id))}
							class="w-fit rounded-sm text-2xs text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
						>
							Open scan
						</a>
					{/if}
				</div>
				<div class="flex min-w-0 flex-col gap-2">
					<div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
						<span class="tabular-nums"
							>Apps {formatCount(change.apps_from)} to {formatCount(change.apps_to)}</span
						>
						{#if total > INLINE_LIMIT}
							<button
								type="button"
								class="flex min-h-7 items-center gap-1.5 rounded-sm text-xs font-medium text-primary hover:underline"
								aria-expanded={open}
								onclick={() => toggle(change.id)}
							>
								Recorded {formatCount(change.added.length)} added · {formatCount(
									change.removed.length
								)} removed
								<ChevronDown class="size-3.5 {open ? 'rotate-180' : ''}" />
							</button>
						{/if}
					</div>
					{#if total <= INLINE_LIMIT || open}
						{@const start = open ? page * PAGE_SIZE : 0}
						{@const entries = [...change.added, ...change.removed]}
						<ul class="flex flex-col gap-1">
							{#each entries.slice(start, start + PAGE_SIZE) as app, i (app)}
								{@render row(app, start + i < change.added.length)}
							{/each}
						</ul>
						{#if total > PAGE_SIZE}
							<ResultsPagination
								noun="change"
								{total}
								{page}
								pageSize={PAGE_SIZE}
								onPage={(value) => (page = value)}
							/>
						{/if}
					{/if}
				</div>
			</li>
		{/each}
	</ul>
</section>
