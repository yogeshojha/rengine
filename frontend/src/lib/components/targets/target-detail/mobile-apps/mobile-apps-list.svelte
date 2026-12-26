<script lang="ts">
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import Smartphone from '@lucide/svelte/icons/smartphone';
	import { Input } from '$lib/components/ui/input';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import BuildBadge from './build-badge.svelte';
	import CopyButton from '$lib/components/copy-button.svelte';
	import Hint from '$lib/components/hint.svelte';
	import PlatformIcon from '$lib/components/icons/platform-icon.svelte';
	import NewBadge from '$lib/components/new-badge.svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import { Button } from '$lib/components/ui/button';
	import { GRANT, PLATFORM, Platform } from '$lib/config/mobile-apps';
	import type { MobileApp, MobileAppsReport } from '$lib/types/mobile-apps';
	import { formatDateTime, formatShortDate } from '$lib/utilities/dates';
	import { externalHref } from '$lib/utilities/links';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		report: MobileAppsReport;
	}

	let { report }: Props = $props();

	const GRID =
		'grid grid-cols-[minmax(0,1fr)_1.75rem] items-center gap-x-3 md:grid-cols-[minmax(0,1fr)_7rem_minmax(0,16rem)_1.75rem]';
	const open = new SvelteSet<string>();
	const pageSize = 25;
	let page = $state(0);
	let search = $state('');
	let term = $derived(search.trim().toLowerCase());
	let large = $derived(report.apps.length > pageSize);
	let matches = $derived(
		large && term
			? report.apps.filter(
					(app) =>
						[app.identifier, app.app_id, app.name, app.team_id, app.seller].some((value) =>
							value?.toLowerCase().includes(term)
						) || app.hosts.some((host) => host.toLowerCase().includes(term))
				)
			: report.apps
	);
	let current = $derived(Math.min(page, Math.max(0, Math.ceil(matches.length / pageSize) - 1)));
	let start = $derived(current * pageSize);

	const key = (app: MobileApp) => `${app.platform}|${app.identifier}`;

	function toggle(id: string) {
		if (open.has(id)) open.delete(id);
		else open.add(id);
	}
</script>

<section class="overflow-hidden rounded-xl border bg-card">
	<div class="flex flex-wrap items-center justify-between gap-3 px-4 pt-3.5 pb-3">
		<SectionHead title="Apps" icon={Smartphone} count={report.apps.length} />
		{#if large}<Input
				class="h-8 sm:max-w-64"
				aria-label="Filter apps"
				placeholder="Filter by name, ID or host"
				type="search"
				bind:value={search}
				oninput={() => (page = 0)}
			/>{/if}
	</div>

	<div
		aria-hidden="true"
		class="{GRID} border-y bg-muted/20 px-4 py-2 text-2xs font-medium tracking-wide text-muted-foreground uppercase"
	>
		<span>App</span>
		<span class="hidden md:inline">Build</span>
		<span class="hidden md:inline">Declared by</span>
		<span></span>
	</div>
	<ul aria-label="Apps">
		{#each matches.slice(start, start + pageSize) as app (key(app))}
			{@const id = key(app)}
			{@const expanded = open.has(id)}
			{@const store = externalHref(app.store_url)}
			<li class="border-b last:border-b-0">
				<div class="{GRID} group px-4 py-2 text-sm">
					<span class="flex min-w-0 items-center gap-1.5">
						<Button
							variant="ghost"
							size="icon-xs"
							class="text-muted-foreground"
							aria-expanded={expanded}
							aria-label="{expanded ? 'Hide' : 'Show'} details of {app.app_id}"
							onclick={() => toggle(id)}
						>
							<ChevronRight class="size-3.5 transition-transform {expanded ? 'rotate-90' : ''}" />
						</Button>
						<Hint text={PLATFORM[app.platform].label}>
							{#snippet child(props)}
								<span {...props} class="flex h-5 shrink-0 items-center text-muted-foreground">
									<PlatformIcon platform={app.platform} />
								</span>
							{/snippet}
						</Hint>
						<span class="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1">
							<span class="flex min-w-0 flex-col">
								{#if app.name}
									<span class="truncate text-sm">{app.name}</span>
								{/if}
								<span
									class="min-w-0 font-mono wrap-anywhere {app.name
										? 'text-2xs text-muted-foreground'
										: 'text-xs'}"
								>
									{#if app.team_id}<span class="text-muted-foreground">{app.team_id}.</span
										>{/if}{app.app_id}
								</span>
							</span>
							{#if app.is_new}
								<Hint text="First declared {formatDateTime(app.first_seen)}">
									{#snippet child(props)}
										<span {...props} class="flex h-5 items-center"><NewBadge /></span>
									{/snippet}
								</Hint>
							{/if}
							<span class="md:hidden"><BuildBadge build={app.build} /></span>
							<span
								class="hidden h-5 shrink-0 items-center opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100 md:flex"
							>
								<CopyButton value={app.identifier} label="Copy app ID" />
							</span>
						</span>
					</span>
					<span class="hidden md:block"><BuildBadge build={app.build} /></span>
					<span class="hidden min-w-0 items-center gap-1.5 text-xs md:flex">
						<span class="min-w-0 truncate font-mono">{app.hosts[0] ?? ''}</span>
						{#if app.hosts.length > 1}
							<span class="shrink-0 text-muted-foreground tabular-nums">
								+{formatCount(app.hosts.length - 1)}
							</span>
						{/if}
					</span>
					<span class="flex justify-end">
						{#if store}
							<Hint text="Open on {PLATFORM[app.platform].store}">
								{#snippet child(props)}
									<Button
										{...props}
										variant="ghost"
										size="icon-xs"
										class="text-muted-foreground"
										href={store}
										target="_blank"
										rel="noopener noreferrer"
										aria-label="Open {app.app_id} on {PLATFORM[app.platform].store}"
									>
										<ExternalLink class="size-3.5" />
									</Button>
								{/snippet}
							</Hint>
						{/if}
					</span>
				</div>

				{#if expanded}
					<dl
						class="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-4 gap-y-1.5 bg-muted/20 px-4 pt-2 pb-3 pl-10 text-xs"
					>
						{#if app.seller}
							<dt class="text-muted-foreground">Developer</dt>
							<dd>{app.seller}</dd>
						{/if}
						{#if app.team_id}
							<dt class="text-muted-foreground">Team ID</dt>
							<dd class="font-mono">{app.team_id}</dd>
						{/if}
						{#if app.platform === Platform.ANDROID}
							<dt class="text-muted-foreground">Signing certificates</dt>
							<dd class="tabular-nums">{formatCount(app.fingerprints)}</dd>
						{/if}
						<dt class="text-muted-foreground">Access</dt>
						<dd class="flex flex-col gap-0.5">
							{#each app.grants as g (g)}
								<span>{GRANT[g].label}</span>
							{/each}
						</dd>
						<dt class="text-muted-foreground">Declared by</dt>
						<dd class="flex flex-col gap-0.5">
							{#each app.hosts as host (host)}
								<span class="font-mono wrap-anywhere">{host}</span>
							{/each}
						</dd>
						<dt class="text-muted-foreground">First declared</dt>
						<dd>{formatShortDate(app.first_seen)}</dd>
					</dl>
				{/if}
			</li>
		{:else}<li class="px-4 py-5 text-sm text-muted-foreground">No matching apps</li>{/each}
	</ul>
	{#if large}
		<ResultsPagination
			noun="app"
			page={current}
			{pageSize}
			total={matches.length}
			onPage={(n) => (page = n)}
		/>
	{/if}
</section>
