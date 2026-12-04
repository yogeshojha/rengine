<script lang="ts">
	import PauseIcon from '@lucide/svelte/icons/pause';
	import PlayIcon from '@lucide/svelte/icons/play';
	import SettingsIcon from '@lucide/svelte/icons/settings-2';
	import CircleStopIcon from '@lucide/svelte/icons/circle-stop';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import * as ScrollArea from '$lib/components/ui/scroll-area';
	import * as Sheet from '$lib/components/ui/sheet';
	import { Switch } from '$lib/components/ui/switch';
	import { Toggle } from '$lib/components/ui/toggle';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { WATCH_FEATURES } from '$lib/config/features';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import WatchDialog from './watch-dialog.svelte';
	import WatchHostRow from './watch-host-row.svelte';
	import SubmissionBadge from './submission-badge.svelte';
	import { watchesApi } from '$lib/api/watches';
	import {
		CADENCE_LABELS,
		EVENT_FILTERS,
		EVENT_ICONS,
		EVENT_TONE_CLASS,
		HOST_FILTERS,
		WATCH_EVENT_ALL,
		WATCH_EVENT_PAGE_SIZE,
		WATCH_EVENT_SCOPE,
		WATCH_HOST_PAGE_SIZE,
		type WatchEventFilter
	} from '$lib/config/watch';
	import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
	import { watchesStore } from '$lib/stores/watches.svelte';
	import { relativeTime } from '$lib/utilities/dates';
	import { SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { plural } from '$lib/utilities/strings';
	import {
		WatchHostFilter,
		WatchStatus,
		type Watch,
		type WatchEvent,
		type WatchHost,
		type WatchHostCounts
	} from '$lib/types/watch';

	interface Props {
		watch: Watch | null;
		projectId: string;
		open: boolean;
		initialFilter?: WatchHostFilter;
		initialTab?: 'hosts' | 'activity';
		onOpenChange: (open: boolean) => void;
		onChanged: (watch: Watch | null) => void;
	}

	let {
		watch,
		projectId,
		open,
		initialFilter = WatchHostFilter.All,
		initialTab = 'hosts',
		onOpenChange,
		onChanged
	}: Props = $props();

	let tab = $state<'hosts' | 'activity'>('hosts');
	let filter = $state<WatchHostFilter>(WatchHostFilter.All);
	let sinceSeen = $state(false);
	let search = $state('');
	let hosts = $state<WatchHost[]>([]);
	let hostTotal = $state(0);
	let hostPage = $state(0);
	let counts = $state<WatchHostCounts | null>(null);
	let events = $state<WatchEvent[]>([]);
	let eventTotal = $state(0);
	let eventPage = $state(0);
	let eventFilter = $state<WatchEventFilter>(WATCH_EVENT_ALL);
	let loading = $state(false);
	let hostsError = $state<string | null>(null);
	let eventsLoading = $state(false);
	let eventsError = $state<string | null>(null);
	let busy = $state(false);
	let settingsOpen = $state(false);
	let stopOpen = $state(false);
	let seenAt = $state<string | null>(null);
	let hostSeq = 0;
	let eventSeq = 0;
	let shownFor = '';
	const muting = new SvelteSet<string>();

	const platformLabel = $derived(watch ? bountyVocabulary.label(watch.platform) : '');
	const paused = $derived(watch?.status === WatchStatus.Paused);
	const since = $derived(sinceSeen ? seenAt : null);

	async function loadHosts() {
		if (!watch) return;
		const seq = ++hostSeq;
		loading = true;
		try {
			const [page, c] = await Promise.all([
				watchesApi.hosts(watch.id, projectId, {
					state: filter,
					since,
					q: search.trim() || null,
					page: hostPage + 1,
					size: WATCH_HOST_PAGE_SIZE
				}),
				watchesApi.hostCounts(watch.id, projectId, since)
			]);
			if (seq !== hostSeq) return;
			hosts = page.items;
			hostTotal = page.total;
			counts = c;
			hostsError = null;
		} catch (error) {
			if (seq !== hostSeq) return;
			hostsError = error instanceof Error ? error.message : 'Hosts not loaded';
			toast.error(hostsError);
		} finally {
			if (seq === hostSeq) loading = false;
		}
	}

	async function loadEvents() {
		if (!watch) return;
		const seq = ++eventSeq;
		eventsLoading = true;
		try {
			const page = await watchesApi.events(watch.id, projectId, {
				page: eventPage + 1,
				size: WATCH_EVENT_PAGE_SIZE,
				kind: eventFilter === WATCH_EVENT_SCOPE ? WATCH_EVENT_SCOPE : null,
				since: eventFilter === WATCH_EVENT_SCOPE && sinceSeen ? seenAt : null
			});
			if (seq !== eventSeq) return;
			events = page.items;
			eventTotal = page.total;
			eventsError = null;
		} catch (error) {
			if (seq !== eventSeq) return;
			eventsError = error instanceof Error ? error.message : 'Activity not loaded';
			toast.error(eventsError);
		} finally {
			if (seq === eventSeq) eventsLoading = false;
		}
	}

	$effect(() => {
		const id = watch?.id;
		if (!open || !id) return;
		untrack(() => {
			const w = watch as Watch;
			tab = initialTab;
			filter = initialFilter;
			search = '';
			hostPage = 0;
			eventPage = 0;
			if (shownFor !== id) {
				shownFor = id;
				hosts = [];
				hostTotal = 0;
				counts = null;
				events = [];
				eventTotal = 0;
			}
			seenAt = w.seen_at;
			eventFilter = initialTab === 'activity' ? WATCH_EVENT_SCOPE : WATCH_EVENT_ALL;
			sinceSeen =
				w.seen_at !== null &&
				((initialFilter === WatchHostFilter.Arrived && w.new_hosts > 0) ||
					(initialFilter === WatchHostFilter.Alerted && w.new_alerts > 0) ||
					(initialTab === 'activity' && w.scope_changes > 0));
			void loadEvents();
			void watchesApi
				.markSeen(id, projectId)
				.then(() => watchesStore.refresh())
				.catch(() => undefined);
		});
	});

	$effect(() => {
		void filter;
		void sinceSeen;
		void hostPage;
		const id = watch?.id;
		if (!open || !id) return;
		untrack(() => void loadHosts());
	});

	let searchTimer: ReturnType<typeof setTimeout> | null = null;
	function onSearch(value: string) {
		search = value;
		if (searchTimer) clearTimeout(searchTimer);
		searchTimer = setTimeout(() => {
			hostPage = 0;
			void loadHosts();
		}, SEARCH_DEBOUNCE_MS);
	}

	async function setStatus(status: WatchStatus) {
		if (!watch) return;
		busy = true;
		try {
			const updated = await watchesApi.update(watch.id, projectId, { status });
			watchesStore.upsert(updated);
			onChanged(updated);
			toast.success(status === WatchStatus.Paused ? 'Watch paused' : 'Watch resumed');
		} catch (error) {
			toast.error(error instanceof Error ? error.message : 'Watch not updated');
		} finally {
			busy = false;
		}
	}

	async function stop() {
		if (!watch) return;
		busy = true;
		try {
			await watchesApi.remove(watch.id, projectId);
			watchesStore.remove(watch.id);
			toast.success('Watch stopped');
			stopOpen = false;
			onChanged(null);
			onOpenChange(false);
		} catch (error) {
			toast.error(error instanceof Error ? error.message : 'Watch not stopped');
		} finally {
			busy = false;
		}
	}

	async function mute(host: WatchHost) {
		if (!watch || muting.has(host.id)) return;
		muting.add(host.id);
		try {
			const updated = await watchesApi.muteHost(watch.id, host.id, projectId);
			hosts = hosts.map((h) => (h.id === updated.id ? updated : h));
		} catch (error) {
			toast.error(error instanceof Error ? error.message : 'Host not updated');
		} finally {
			muting.delete(host.id);
		}
	}

	function onSaved(updated: Watch) {
		watchesStore.upsert(updated);
		onChanged(updated);
	}

	const filterCounts = $derived<Record<string, number>>({
		all: counts?.all ?? 0,
		arrived: counts?.arrived ?? 0,
		alerted: counts?.alerted ?? 0,
		unresolved: counts?.unresolved ?? 0,
		out_of_scope: counts?.out_of_scope ?? 0
	});
</script>

<Sheet.Root {open} {onOpenChange}>
	<Sheet.Content class="flex w-full flex-col gap-0 p-0 sm:max-w-2xl">
		{#if watch}
			<Sheet.Header class="gap-2 border-b px-5 py-4 pr-12">
				<Sheet.Title class="flex flex-wrap items-center gap-2">
					<span class="min-w-0 truncate">{watch.program_name}</span>
					{#if paused}
						<Badge variant="secondary">Paused</Badge>
					{:else}
						<Badge variant="success">Watching</Badge>
					{/if}
					<SubmissionBadge submission={watch.submission_state} />
					{#if watch.baseline.status}
						<Badge variant="outline" class="text-muted-foreground">
							{watch.baseline.engine_name} · {CADENCE_LABELS[watch.cadence]}
						</Badge>
					{/if}
				</Sheet.Title>
				<Sheet.Description class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
					<span class="font-mono">@{watch.handle}</span>
					<span>{platformLabel}</span>
					<span class="tabular-nums">{plural(watch.targets, 'target')}</span>
					<span class="font-mono">
						{watch.watch_items
							.slice(0, 6)
							.map((i) => (i.startsWith('.') ? `*${i}` : i))
							.join(' · ')}{watch.items_total > 6 ? ` · ${watch.items_total - 6} more` : ''}
					</span>
					{#if watch.last_certificate_at}
						<span>Last certificate {relativeTime(watch.last_certificate_at)}</span>
					{/if}
					{#if watch.rate_limit}
						<span class="tabular-nums">{watch.rate_limit} req/s</span>
					{/if}
				</Sheet.Description>
				{#if watch.last_error}
					<p class="text-xs text-destructive">{watch.last_error}</p>
				{/if}
				<div class="flex flex-wrap items-center gap-2 pt-1">
					<GrantedControl feature={WATCH_FEATURES}>
						{#snippet children({ denied, props })}
							{#if paused}
								<LoadingButton
									{...props}
									loading={busy}
									loadingLabel="Resuming"
									size="sm"
									variant="outline"
									disabled={denied}
									onclick={() => setStatus(WatchStatus.Active)}
								>
									<PlayIcon class="size-3.5" />
									Resume
								</LoadingButton>
							{:else}
								<LoadingButton
									{...props}
									loading={busy}
									loadingLabel="Pausing"
									size="sm"
									variant="outline"
									disabled={denied}
									onclick={() => setStatus(WatchStatus.Paused)}
								>
									<PauseIcon class="size-3.5" />
									Pause
								</LoadingButton>
							{/if}
						{/snippet}
					</GrantedControl>
					<GrantedControl feature={WATCH_FEATURES}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								size="sm"
								variant="outline"
								disabled={denied}
								onclick={() => (settingsOpen = true)}
							>
								<SettingsIcon class="size-3.5" />
								Settings
							</Button>
						{/snippet}
					</GrantedControl>
					<Button
						size="sm"
						variant="ghost"
						class="text-muted-foreground"
						onclick={() => (stopOpen = true)}
					>
						<CircleStopIcon class="size-3.5" />
						Stop watching
					</Button>
				</div>
			</Sheet.Header>

			<div class="border-b px-2">
				<CountTabs
					tabs={[
						{ key: 'hosts', label: 'Hosts' },
						{ key: 'activity', label: 'Activity' }
					]}
					counts={{ hosts: counts?.all ?? watch.hosts_seen, activity: eventTotal }}
					value={tab}
					onChange={(k) => (tab = k as 'hosts' | 'activity')}
				/>
			</div>

			{#if tab === 'hosts'}
				<div class="flex flex-wrap items-center gap-2 border-b px-5 py-2">
					{#each HOST_FILTERS as f (f.key)}
						<Toggle
							size="sm"
							variant="outline"
							pressed={filter === f.key}
							onPressedChange={() => {
								filter = f.key;
								hostPage = 0;
							}}
							class="h-7 gap-1.5 px-2.5 text-xs"
						>
							{f.label}
							<span class="text-2xs tabular-nums text-muted-foreground">{filterCounts[f.key]}</span>
						</Toggle>
					{/each}
					<div class="ml-auto flex items-center gap-3">
						{#if seenAt}
							<label class="flex items-center gap-2 text-xs text-muted-foreground">
								<Switch checked={sinceSeen} onCheckedChange={(v) => (sinceSeen = v)} />
								Since last visit
							</label>
						{/if}
						<Input
							value={search}
							oninput={(e) => onSearch((e.currentTarget as HTMLInputElement).value)}
							placeholder="Filter hosts"
							aria-label="Filter hosts"
							class="h-7 w-40 text-xs"
						/>
					</div>
				</div>
				<ScrollArea.Root class="min-h-0 flex-1">
					{#if loading && hosts.length === 0}
						<RowSkeleton
							rows={6}
							avatar="size-4 rounded"
							trailing="h-5 w-20 rounded-full"
							padding="px-5"
						/>
					{:else if hostsError && hosts.length === 0}
						<EmptyState
							icon={TriangleAlertIcon}
							title="Hosts not loaded"
							description={hostsError}
							compact
							class="rounded-none border-0 bg-transparent py-16"
						>
							<Button variant="outline" size="sm" onclick={() => loadHosts()}>Retry</Button>
						</EmptyState>
					{:else if hosts.length === 0}
						<EmptyState
							title={counts?.all === 0 ? 'No certificates' : 'No hosts match'}
							compact
							class="rounded-none border-0 bg-transparent py-16"
						/>
					{:else}
						{#each hosts as host (host.id)}
							<WatchHostRow {host} muting={muting.has(host.id)} onMute={mute} />
						{/each}
					{/if}
				</ScrollArea.Root>
				{#if hostTotal > WATCH_HOST_PAGE_SIZE}
					<ResultsPagination
						page={hostPage}
						pageSize={WATCH_HOST_PAGE_SIZE}
						total={hostTotal}
						noun="host"
						onPage={(p) => (hostPage = p)}
					/>
				{/if}
			{:else}
				<div class="flex flex-wrap items-center gap-2 border-b px-5 py-2">
					{#each EVENT_FILTERS as f (f.key)}
						<Toggle
							size="sm"
							variant="outline"
							pressed={eventFilter === f.key}
							onPressedChange={() => {
								eventFilter = f.key;
								eventPage = 0;
								void loadEvents();
							}}
							class="h-7 px-2.5 text-xs"
						>
							{f.label}
						</Toggle>
					{/each}
					{#if seenAt && eventFilter === WATCH_EVENT_SCOPE}
						<label class="ml-auto flex items-center gap-2 text-xs text-muted-foreground">
							<Switch
								checked={sinceSeen}
								onCheckedChange={(v) => {
									sinceSeen = v;
									void loadEvents();
								}}
							/>
							Since last visit
						</label>
					{/if}
				</div>
				<ScrollArea.Root class="min-h-0 flex-1">
					{#if eventsLoading && events.length === 0}
						<RowSkeleton rows={6} avatar="size-4 rounded" trailing="h-3 w-16" padding="px-5" />
					{:else if eventsError && events.length === 0}
						<EmptyState
							icon={TriangleAlertIcon}
							title="Activity not loaded"
							description={eventsError}
							compact
							class="rounded-none border-0 bg-transparent py-16"
						>
							<Button variant="outline" size="sm" onclick={() => loadEvents()}>Retry</Button>
						</EmptyState>
					{:else if events.length === 0}
						<EmptyState
							title={eventFilter === WATCH_EVENT_SCOPE ? 'No scope changes' : 'No activity'}
							compact
							class="rounded-none border-0 bg-transparent py-16"
						/>
					{:else}
						{#each events as event (event.id)}
							{@const Icon = EVENT_ICONS[event.kind]}
							<div
								class="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-3 border-b px-5 py-3 last:border-b-0"
							>
								<span class="flex h-5 items-center" aria-hidden="true">
									<Icon class="size-4 {EVENT_TONE_CLASS[event.kind] ?? 'text-muted-foreground'}" />
								</span>
								<div class="flex min-w-0 flex-col gap-0.5">
									<span class="text-sm">
										{event.label}
										{#if event.name}
											<span class="font-mono text-xs">· {event.name}</span>
										{/if}
									</span>
									{#if event.detail}
										<span class="text-xs whitespace-pre-line text-muted-foreground"
											>{event.detail}</span
										>
									{/if}
								</div>
								<span class="text-2xs text-muted-foreground">{relativeTime(event.created_at)}</span>
							</div>
						{/each}
					{/if}
				</ScrollArea.Root>
				{#if eventTotal > WATCH_EVENT_PAGE_SIZE}
					<ResultsPagination
						page={eventPage}
						pageSize={WATCH_EVENT_PAGE_SIZE}
						total={eventTotal}
						noun="event"
						onPage={(p) => {
							eventPage = p;
							void loadEvents();
						}}
					/>
				{/if}
			{/if}
		{/if}
	</Sheet.Content>
</Sheet.Root>

{#if watch}
	<WatchDialog
		program={{
			name: watch.program_name,
			handle: watch.handle,
			platform: watch.platform,
			platform_label: platformLabel
		}}
		{projectId}
		open={settingsOpen}
		existing={watch}
		onOpenChange={(v) => (settingsOpen = v)}
		{onSaved}
	/>
	<ConfirmDialog
		bind:open={stopOpen}
		title="Stop watching {watch.program_name}"
		description="The watch, its certificate ledger, its baseline schedule and its scan context are removed."
		confirmLabel="Stop watching"
		loadingLabel="Stopping"
		destructive
		loading={busy}
		onOpenChange={(v) => (stopOpen = v)}
		onConfirm={stop}
	/>
{/if}
