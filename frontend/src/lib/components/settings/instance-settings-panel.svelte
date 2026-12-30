<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as Card from '$lib/components/ui/card/index.js';
	import * as Select from '$lib/components/ui/select/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import SettingRow from './setting-row.svelte';
	import SettingSection from './setting-section.svelte';
	import TimezonePicker from './timezone-picker.svelte';
	import UpdateStatusRow from './update-status-row.svelte';
	import { instanceSettingsStore } from '$lib/stores/instanceSettings.svelte';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { updates } from '$lib/stores/updates.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { INSTANCE_MODES, MODE_LABELS, coerceInstanceMode } from '$lib/config/capabilities';
	import { AUTOMATIC, CONCURRENT_SCAN_CHOICES } from '$lib/config/scan-admission';
	import { SCAN_RETENTION, SCREENSHOT_RETENTION, retentionLabel } from '$lib/config/retention';
	import { SOURCE_NAME } from '$lib/config/infostealer';
	import { SOURCE_IP_SERVICE } from '$lib/config/source-ip';
	import type { InstanceSettingsUpdate } from '$lib/types/instance-settings';

	let loading = $state(true);
	let saving = $state(false);
	let name = $state('');
	let nameError = $state('');

	const settings = $derived(instanceSettingsStore.settings);
	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	const locked = $derived(!isAdmin || saving);

	const automaticLabel = $derived(
		settings?.concurrent_scans_auto ? `Automatic · ${settings.concurrent_scans_auto}` : 'Automatic'
	);
	const concurrency = $derived([
		{ value: String(AUTOMATIC), label: automaticLabel },
		...CONCURRENT_SCAN_CHOICES.map((n) => ({ value: String(n), label: String(n) }))
	]);

	async function load() {
		loading = true;
		await instanceSettingsStore.fetch();
		loading = false;
	}

	onMount(() => {
		if (instanceSettingsStore.hasFetched) loading = false;
		else void load();
	});

	$effect(() => {
		const current = settings?.instance_name;
		if (current !== undefined) untrack(() => (name = current));
	});

	async function save(patch: InstanceSettingsUpdate, label: string) {
		saving = true;
		try {
			const updated = await instanceSettingsStore.update(patch);
			if (!updated) return null;
			capabilitiesStore.setMode(updated.mode);
			capabilitiesStore.setInstanceName(updated.instance_name);
			toast.success(`${label} saved`);
			return updated;
		} finally {
			saving = false;
		}
	}

	async function saveUpdateChecks(on: boolean) {
		if (!(await save({ update_checks: on }, 'Update check'))) return;
		if (on) await updates.check().catch(() => updates.fetch(true));
		else await updates.fetch(true);
	}

	function commitName() {
		if (!settings) return;
		const next = name.trim();
		if (next === settings.instance_name) return;
		if (!next) {
			name = settings.instance_name;
			nameError = 'Instance name is required';
			return;
		}
		void save({ instance_name: next }, 'Instance name').then((updated) => {
			if (!updated && settings) name = settings.instance_name;
		});
	}
</script>

{#if loading && !settings}
	<Card.Root class="gap-3 p-4">
		<Skeleton class="h-4 w-24" />
		<Skeleton class="h-9 w-full" />
		<Skeleton class="h-9 w-full" />
		<Skeleton class="h-9 w-full" />
	</Card.Root>
{:else if !settings}
	<EmptyState compact icon={TriangleAlertIcon} title="Settings not loaded">
		<Button variant="outline" size="sm" onclick={load}>Retry</Button>
	</EmptyState>
{:else}
	<Card.Root class="gap-0 overflow-hidden py-0">
		<SettingSection title="Instance">
			<SettingRow label="Name" help="Shown in browser tab titles" for="instance-name">
				<div class="flex w-60 flex-col gap-3">
					<Input
						id="instance-name"
						bind:value={name}
						maxlength={120}
						autocomplete="off"
						class="h-8 w-60"
						disabled={locked}
						aria-invalid={!!nameError}
						aria-describedby={nameError ? 'instance-name-error' : undefined}
						oninput={() => (nameError = '')}
						onblur={commitName}
						onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
					/>
					{#if nameError}
						<p id="instance-name-error" class="text-sm text-destructive" role="alert">
							{nameError}
						</p>
					{/if}
				</div>
			</SettingRow>
			<SettingRow label="Time zone" help="Schedules and What's new dates" for="instance-timezone">
				<TimezonePicker
					id="instance-timezone"
					value={settings.timezone}
					disabled={locked}
					onChange={(zone) => save({ timezone: zone }, 'Time zone')}
				/>
			</SettingRow>
			<SettingRow
				label="Mode"
				help="Bug bounty adds Bounty Hub, bug bounty platforms and program watches"
				for="instance-mode"
			>
				<Select.Root
					type="single"
					value={coerceInstanceMode(settings.mode)}
					onValueChange={(v) => v && v !== settings.mode && save({ mode: v }, 'Mode')}
					disabled={locked}
				>
					<Select.Trigger id="instance-mode" size="sm" class="w-60">
						{MODE_LABELS[coerceInstanceMode(settings.mode)]}
					</Select.Trigger>
					<Select.Content>
						{#each INSTANCE_MODES as mode (mode.value)}
							<Select.Item value={mode.value} label={mode.label}>{mode.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
		</SettingSection>

		<SettingSection title="Scanning">
			<SettingRow
				label="Concurrent scans"
				help="Scans past the limit wait in launch order"
				for="instance-concurrency"
			>
				<Select.Root
					type="single"
					value={String(settings.concurrent_scans)}
					onValueChange={(v) =>
						v !== undefined &&
						Number(v) !== settings.concurrent_scans &&
						save({ concurrent_scans: Number(v) }, 'Concurrent scans')}
					disabled={locked}
				>
					<Select.Trigger id="instance-concurrency" size="sm" class="w-60">
						{concurrency.find((o) => o.value === String(settings.concurrent_scans))?.label ??
							settings.concurrent_scans}
					</Select.Trigger>
					<Select.Content>
						{#each concurrency as option (option.value)}
							<Select.Item value={option.value} label={option.label}>{option.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
			<SettingRow
				label="Re-check certificates"
				help="Refreshes certificate expiry between scans"
				for="instance-cert-recheck"
			>
				<Switch
					id="instance-cert-recheck"
					checked={settings.cert_recheck_enabled}
					disabled={locked}
					onCheckedChange={(v) => save({ cert_recheck_enabled: v }, 'Certificate re-check')}
				/>
			</SettingRow>
			<SettingRow
				label="Infostealer lookups"
				help="Sends each domain target to {SOURCE_NAME}"
				for="instance-infostealer"
			>
				<Switch
					id="instance-infostealer"
					checked={settings.infostealer_lookups}
					disabled={locked}
					onCheckedChange={(v) => save({ infostealer_lookups: v }, 'Infostealer lookups')}
				/>
			</SettingRow>
			<SettingRow
				label="Mobile app lookups"
				help="Sends the hostnames of each domain target to Apple and Google"
				for="instance-mobile-apps"
			>
				<Switch
					id="instance-mobile-apps"
					checked={settings.mobile_app_lookups}
					disabled={locked}
					onCheckedChange={(v) => save({ mobile_app_lookups: v }, 'Mobile app lookups')}
				/>
			</SettingRow>
			<SettingRow
				label="Record source IP"
				help="Checked through {SOURCE_IP_SERVICE} at the start and end of each scan"
				for="instance-source-ip"
			>
				<Switch
					id="instance-source-ip"
					checked={settings.source_ip_lookups}
					disabled={locked}
					onCheckedChange={(v) => save({ source_ip_lookups: v }, 'Source IP recording')}
				/>
			</SettingRow>
			<SettingRow
				label="Replay known exploited findings"
				help="Automatically retests findings linked to known exploited vulnerabilities after each scan. No approval required."
				for="instance-replay-kev"
			>
				<Switch
					id="instance-replay-kev"
					checked={settings.investigate_replay_kev}
					disabled={locked}
					onCheckedChange={(v) => save({ investigate_replay_kev: v }, 'Known exploited replay')}
				/>
			</SettingRow>
		</SettingSection>

		<SettingSection title="Retention">
			<SettingRow
				label="Scan history"
				help="The latest scan for each target is retained."
				for="instance-scan-retention"
			>
				<Select.Root
					type="single"
					value={String(settings.scan_history_retention_days)}
					onValueChange={(v) =>
						v !== undefined &&
						Number(v) !== settings.scan_history_retention_days &&
						save({ scan_history_retention_days: Number(v) }, 'Scan history retention')}
					disabled={locked}
				>
					<Select.Trigger id="instance-scan-retention" size="sm" class="w-60">
						{retentionLabel(SCAN_RETENTION, String(settings.scan_history_retention_days))}
					</Select.Trigger>
					<Select.Content>
						{#each SCAN_RETENTION as option (option.value)}
							<Select.Item value={option.value} label={option.label}>{option.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
			<SettingRow label="Screenshots and response bodies" for="instance-evidence-retention">
				<Select.Root
					type="single"
					value={String(settings.screenshot_retention_days)}
					onValueChange={(v) =>
						v !== undefined &&
						Number(v) !== settings.screenshot_retention_days &&
						save({ screenshot_retention_days: Number(v) }, 'Evidence retention')}
					disabled={locked}
				>
					<Select.Trigger id="instance-evidence-retention" size="sm" class="w-60">
						{retentionLabel(SCREENSHOT_RETENTION, String(settings.screenshot_retention_days))}
					</Select.Trigger>
					<Select.Content>
						{#each SCREENSHOT_RETENTION as option (option.value)}
							<Select.Item value={option.value} label={option.label}>{option.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
		</SettingSection>

		<SettingSection title="Updates">
			<SettingRow
				label="Check for updates"
				help="Daily release check on GitHub."
				for="instance-update-checks"
			>
				<Switch
					id="instance-update-checks"
					checked={settings.update_checks}
					disabled={locked}
					onCheckedChange={(v) => saveUpdateChecks(v)}
				/>
			</SettingRow>
			{#if isAdmin}
				<UpdateStatusRow />
			{/if}
		</SettingSection>

		{#if !isAdmin}
			<div class="border-t px-4 py-2.5 text-xs text-muted-foreground">
				Administrator access required to edit settings.
			</div>
		{/if}
	</Card.Root>
{/if}
