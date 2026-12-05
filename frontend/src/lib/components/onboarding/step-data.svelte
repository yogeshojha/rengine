<script lang="ts">
	import * as Card from '$lib/components/ui/card/index.js';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import CheckStatus from '$lib/components/settings/check-status.svelte';
	import { formatCount } from '$lib/utilities/numbers';
	import { onDestroy, onMount } from 'svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw';
	import * as Select from '$lib/components/ui/select/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import { datasetsApi } from '$lib/api/datasets';
	import { instanceSettingsApi } from '$lib/api/instanceSettings';
	import { threatIntelApi } from '$lib/api/threat-intel';
	import { FEED_STATUS_DOT, FeedStatus } from '$lib/config/threat-intel';
	import { SCAN_RETENTION, SCREENSHOT_RETENTION, retentionLabel } from '$lib/config/retention';
	import type { DatasetRead, QueueHealth } from '$lib/types/dataset';
	import type { InstanceSettingsUpdate } from '$lib/types/instance-settings';
	import type { StepProps } from '$lib/types/onboarding';

	let { next, setFooter }: StepProps = $props();

	const POLL_MS = 3000;
	const QUEUED_FOR_MS = 120_000;

	let datasets = $state<DatasetRead[] | null>(null);
	let loadError = $state<string | null>(null);
	let health = $state<QueueHealth | null>(null);
	let checking = $state(false);
	let autoSync = $state<boolean | null>(null);
	let togglingAuto = $state(false);
	let scanRetention = $state('');
	let shotRetention = $state('');
	let storedRetention = $state<{ scan: string; shot: string } | null>(null);
	let busy = $state(false);
	let destroyed = false;
	let timer: ReturnType<typeof setTimeout> | null = null;

	// kind -> the attempt the request was made against
	const queued = new SvelteMap<string, { at: number; attempt: string | null }>();

	const missing = $derived(health?.queues.filter((q) => q.workers === 0) ?? []);
	const services = $derived([...new Set(missing.map((q) => q.service))]);
	const workersOnline = $derived(!!health?.responded && missing.length === 0);
	const nightly = $derived((datasets ?? []).filter((d) => d.auto_sync).map((d) => d.label));
	const workerHelp = $derived.by(() => {
		if (!health) return undefined;
		if (!health.responded) {
			return 'Workers did not respond. Check that the worker services are running.';
		}
		if (missing.length) {
			return `Queues without a worker: ${missing.map((q) => q.name).join(', ')}. Start ${joined(services)}.`;
		}
		return `${health.queues.length} of ${health.queues.length} queues have a worker`;
	});

	function joined(items: string[]): string {
		if (items.length < 2) return items[0] ?? '';
		return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
	}

	$effect(() => {
		setFooter({ onNext: handleNext, nextLabel: 'Continue', nextLoading: busy });
	});

	function schedule() {
		if (timer) clearTimeout(timer);
		timer = null;
		if (destroyed) return;
		const loading = (datasets ?? []).some((d) => d.status === FeedStatus.SYNCING);
		if (loading || queued.size > 0) timer = setTimeout(loadDatasets, POLL_MS);
	}

	async function loadDatasets() {
		try {
			datasets = await datasetsApi.list();
			loadError = null;
			const now = Date.now();
			for (const [kind, request] of queued) {
				const row = datasets.find((d) => d.kind === kind);
				const started =
					!row || row.status === FeedStatus.SYNCING || row.last_attempt_at !== request.attempt;
				if (started || now - request.at > QUEUED_FOR_MS) queued.delete(kind);
			}
		} catch (e) {
			loadError = e instanceof Error ? e.message : 'Datasets not loaded';
		}
		schedule();
	}

	async function checkWorkers() {
		checking = true;
		try {
			health = await datasetsApi.queues();
		} catch {
			health = { responded: false, queues: [] };
		} finally {
			checking = false;
		}
	}

	async function loadRetention() {
		try {
			const settings = await instanceSettingsApi.get();
			scanRetention = String(settings.scan_history_retention_days);
			shotRetention = String(settings.screenshot_retention_days);
			storedRetention = { scan: scanRetention, shot: shotRetention };
		} catch {
			storedRetention = null;
		}
	}

	async function loadAutoSync() {
		try {
			autoSync = (await threatIntelApi.status()).auto_sync;
		} catch {
			autoSync = null;
		}
	}

	onMount(() => {
		void loadDatasets();
		void checkWorkers();
		void loadRetention();
		void loadAutoSync();
	});

	onDestroy(() => {
		destroyed = true;
		if (timer) clearTimeout(timer);
	});

	function action(d: DatasetRead): string | null {
		if (d.status === FeedStatus.EMPTY) return 'Download';
		if (d.status === FeedStatus.FAILED) return 'Retry';
		if (d.status === FeedStatus.STALE) return 'Refresh';
		return null;
	}

	async function download(d: DatasetRead) {
		queued.set(d.kind, { at: Date.now(), attempt: d.last_attempt_at });
		try {
			const result = await datasetsApi.sync(d.kind);
			if (!result.queued) {
				queued.delete(d.kind);
				toast.error(result.detail ?? `${d.label} download not started`);
			}
		} catch (e) {
			queued.delete(d.kind);
			toast.error(e instanceof Error ? e.message : `${d.label} download not started`);
		}
		schedule();
	}

	async function toggleAuto(on: boolean) {
		togglingAuto = true;
		try {
			autoSync = (await threatIntelApi.setAutoSync(on)).auto_sync;
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Nightly sync not saved');
		} finally {
			togglingAuto = false;
		}
	}

	async function handleNext() {
		const patch: InstanceSettingsUpdate = {};
		if (storedRetention && scanRetention !== storedRetention.scan)
			patch.scan_history_retention_days = Number(scanRetention);
		if (storedRetention && shotRetention !== storedRetention.shot)
			patch.screenshot_retention_days = Number(shotRetention);
		if (Object.keys(patch).length === 0) {
			next();
			return;
		}
		busy = true;
		try {
			const saved = await instanceSettingsApi.update(patch);
			storedRetention = {
				scan: String(saved.scan_history_retention_days),
				shot: String(saved.screenshot_retention_days)
			};
			next();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Retention not saved');
		} finally {
			busy = false;
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingSection title="Workers">
		<SettingRow label="Scan and job queues" help={workerHelp}>
			{#if !health}
				<CheckStatus label="Checking" busy busyLabel="Checking" />
			{:else if workersOnline}
				<CheckStatus check="ok" label="Online" />
			{:else}
				<CheckStatus check="failed" label={health.responded ? 'Not running' : 'No response'} />
				<LoadingButton
					variant="outline"
					size="sm"
					loading={checking}
					loadingLabel="Checking"
					onclick={() => checkWorkers()}
				>
					<RefreshCwIcon class="size-3.5" />
					Check again
				</LoadingButton>
			{/if}
		</SettingRow>
	</SettingSection>

	<SettingSection title="Datasets">
		{#if datasets === null && !loadError}
			{#each [0, 1, 2, 3] as i (i)}
				<div class="border-t border-border/60 px-4 py-3">
					<Skeleton class="h-4 w-40" />
					<Skeleton class="mt-1.5 h-3 w-64 max-w-full" />
				</div>
			{/each}
		{:else if loadError && datasets === null}
			<SettingRow label="Datasets not loaded" error={loadError}>
				<Button variant="outline" size="sm" onclick={() => loadDatasets()}>Retry</Button>
			</SettingRow>
		{:else if datasets}
			{#each datasets as d (d.kind)}
				{@const waiting = queued.has(d.kind) && d.status !== FeedStatus.SYNCING}
				{@const live = waiting || d.status === FeedStatus.SYNCING}
				{@const label = action(d)}
				<SettingRow
					label={d.label}
					badge={d.recommended ? 'Recommended' : undefined}
					help={d.description}
					error={d.status === FeedStatus.FAILED ? d.error : null}
				>
					{#if d.rows}
						<span class="text-xs text-muted-foreground tabular-nums">
							{formatCount(d.rows)}
							{d.rows_noun}
						</span>
					{/if}
					<CheckStatus
						dot={FEED_STATUS_DOT[waiting ? FeedStatus.SYNCING : d.status]}
						label={waiting ? 'Queued' : d.status_label}
					/>
					{#if label && !live}
						<Button variant="outline" size="sm" onclick={() => download(d)}>{label}</Button>
					{/if}
				</SettingRow>
			{/each}
			{#if nightly.length && autoSync !== null}
				<SettingRow
					label="Nightly sync"
					help="{joined(nightly)} download every night"
					for="setup-nightly-sync"
				>
					<Switch
						id="setup-nightly-sync"
						checked={autoSync}
						disabled={togglingAuto}
						onCheckedChange={toggleAuto}
					/>
				</SettingRow>
			{/if}
		{/if}
	</SettingSection>

	<SettingSection title="Retention">
		<SettingRow
			label="Scan history"
			help="Excludes the newest run of each target"
			for="setup-scan-retention"
		>
			<Select.Root type="single" bind:value={scanRetention} disabled={!storedRetention}>
				<Select.Trigger id="setup-scan-retention" size="sm" class="w-60">
					{scanRetention ? retentionLabel(SCAN_RETENTION, scanRetention) : ''}
				</Select.Trigger>
				<Select.Content>
					{#each SCAN_RETENTION as o (o.value)}
						<Select.Item value={o.value} label={o.label}>{o.label}</Select.Item>
					{/each}
				</Select.Content>
			</Select.Root>
		</SettingRow>
		<SettingRow label="Screenshots and response bodies" for="setup-evidence-retention">
			<Select.Root type="single" bind:value={shotRetention} disabled={!storedRetention}>
				<Select.Trigger id="setup-evidence-retention" size="sm" class="w-60">
					{shotRetention ? retentionLabel(SCREENSHOT_RETENTION, shotRetention) : ''}
				</Select.Trigger>
				<Select.Content>
					{#each SCREENSHOT_RETENTION as o (o.value)}
						<Select.Item value={o.value} label={o.label}>{o.label}</Select.Item>
					{/each}
				</Select.Content>
			</Select.Root>
		</SettingRow>
	</SettingSection>
</Card.Root>
