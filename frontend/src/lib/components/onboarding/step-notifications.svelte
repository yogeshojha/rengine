<script lang="ts">
	import { Input } from '$lib/components/ui/input/index.js';
	import * as Card from '$lib/components/ui/card/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import * as Select from '$lib/components/ui/select/index.js';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import SettingTest, { type TestResult } from '$lib/components/settings/setting-test.svelte';
	import { toast } from 'svelte-sonner';
	import { notificationChannelsApi } from '$lib/api/notificationChannels';
	import {
		defaultNotificationPreference,
		type NotifProvider
	} from '$lib/types/notification-channel';
	import {
		NOTIFICATION_PROVIDERS,
		ONBOARDING_NOTIFICATION_PROVIDERS as PROVIDERS,
		SHARED_BOT_FIELD,
		SHARED_BOT_KEY,
		SHARED_BOT_PROVIDER
	} from '$lib/config/notification-providers';
	import {
		CHANNEL_LEVELS,
		DEFAULT_CHANNEL_LEVEL,
		channelEventsFor
	} from '$lib/config/notification-events';
	import { apiKeysApi } from '$lib/api/api-keys';
	import type { StepProps } from '$lib/types/onboarding';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { SvelteSet } from 'svelte/reactivity';

	let { next, setFooter }: StepProps = $props();
	const elsewhere = new Intl.ListFormat('en-GB', { type: 'conjunction' }).format(
		NOTIFICATION_PROVIDERS.filter((m) => !PROVIDERS.includes(m)).map((m) => m.name)
	);
	const categories = $derived(channelEventsFor((c) => capabilitiesStore.has(c)));

	interface ChannelDraft {
		enabled: boolean;
		config: Record<string, string>;
		createdId: string | null;
		testing: boolean;
		tested: TestResult | null;
	}

	function blankDraft(): ChannelDraft {
		return { enabled: false, config: {}, createdId: null, testing: false, tested: null };
	}

	let drafts = $state(
		Object.fromEntries(PROVIDERS.map((m) => [m.provider, blankDraft()])) as Record<
			NotifProvider,
			ChannelDraft
		>
	);

	const NESTED = 'bg-muted/30 pl-8';

	let pref = $state(defaultNotificationPreference());
	let busy = $state(false);

	let severityLabel = $derived(CHANNEL_LEVELS.find((s) => s.value === pref.min_severity)?.label);
	let anyEnabled = $derived(PROVIDERS.some((m) => drafts[m.provider].enabled));

	$effect(() => {
		setFooter({ onNext: handleNext, nextLabel: 'Continue', nextLoading: busy, canSkip: true });
	});

	function isConfigured(p: NotifProvider): boolean {
		const meta = PROVIDERS.find((m) => m.provider === p);
		if (!meta) return false;
		const d = drafts[p];
		return meta.fields.every((f) => !f.required || (d.config[f.key] ?? '').trim() !== '');
	}

	function setField(p: NotifProvider, key: string, value: string) {
		const d = drafts[p];
		d.config = { ...d.config, [key]: value };
		d.createdId = null;
		d.tested = null;
	}

	function toggleCategory(value: string, on: boolean) {
		const set = new SvelteSet(pref.types);
		if (on) set.add(value);
		else set.delete(value);
		pref = { ...pref, types: [...set] };
	}

	function buildConfig(p: NotifProvider): Record<string, string> {
		const meta = PROVIDERS.find((m) => m.provider === p);
		const out: Record<string, string> = {};
		for (const f of meta?.fields ?? []) out[f.key] = (drafts[p].config[f.key] ?? '').trim();
		return out;
	}

	async function handleTest(p: NotifProvider) {
		if (!isConfigured(p)) {
			toast.error('Required channel details missing');
			return;
		}
		const d = drafts[p];
		d.testing = true;
		try {
			const result = await notificationChannelsApi.testConfig({
				provider: p,
				config: buildConfig(p)
			});
			d.tested = { ok: result.success, message: result.message };
		} catch (e) {
			d.tested = { ok: false, message: e instanceof Error ? e.message : 'Test not sent' };
		} finally {
			d.testing = false;
		}
	}

	async function channelConfig(p: NotifProvider): Promise<Record<string, string>> {
		const config = buildConfig(p);
		const token = config[SHARED_BOT_FIELD];
		if (p !== SHARED_BOT_PROVIDER || !token) return config;
		await apiKeysApi.upsert(SHARED_BOT_KEY, token);
		return { ...config, [SHARED_BOT_FIELD]: '' };
	}

	async function handleNext() {
		const pending = PROVIDERS.filter((m) => drafts[m.provider].enabled);
		const incomplete = pending.find((m) => !isConfigured(m.provider));
		if (incomplete) {
			toast.error(`${incomplete.name} fields are empty`);
			return;
		}
		busy = true;
		try {
			for (const meta of pending) {
				const d = drafts[meta.provider];
				if (d.createdId) {
					await notificationChannelsApi.update(d.createdId, { events: pref });
				} else {
					const created = await notificationChannelsApi.create({
						name: meta.name,
						provider: meta.provider,
						config: await channelConfig(meta.provider),
						events: pref
					});
					d.createdId = created.id;
				}
			}
			next();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Notification channels not saved');
		} finally {
			busy = false;
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingSection title="Channels">
		{#each PROVIDERS as meta (meta.provider)}
			{@const d = drafts[meta.provider]}
			<SettingRow label={meta.name} for="setup-channel-{meta.provider}">
				<Switch
					id="setup-channel-{meta.provider}"
					checked={d.enabled}
					disabled={busy}
					onCheckedChange={(on) => (drafts[meta.provider].enabled = on)}
				/>
			</SettingRow>
			{#if d.enabled}
				{#each meta.fields as field (field.key)}
					{@const id = `setup-channel-${meta.provider}-${field.key}`}
					<SettingRow
						label={field.label}
						help={meta.provider === SHARED_BOT_PROVIDER && field.key === SHARED_BOT_FIELD
							? `Saved as the ${meta.name} API key. Remote control uses the same bot.`
							: undefined}
						for={id}
						class={NESTED}
					>
						{#if field.kind === 'secret'}
							<div class="w-60">
								<PasswordField
									{id}
									noun={field.label.toLowerCase()}
									autocomplete="off"
									placeholder={field.placeholder}
									class="h-8"
									mono
									disabled={busy}
									bind:value={
										() => d.config[field.key] ?? '', (v) => setField(meta.provider, field.key, v)
									}
								/>
							</div>
						{:else}
							<Input
								{id}
								value={d.config[field.key] ?? ''}
								placeholder={field.placeholder}
								autocomplete="off"
								spellcheck={false}
								class="h-8 w-60 font-mono text-xs"
								disabled={busy}
								oninput={(e) => setField(meta.provider, field.key, e.currentTarget.value)}
							/>
						{/if}
					</SettingRow>
				{/each}
				<SettingTest
					label="Delivery"
					action="Send test"
					okLabel="Sent"
					result={d.tested}
					testing={d.testing}
					disabled={busy || !isConfigured(meta.provider)}
					class={NESTED}
					onTest={() => handleTest(meta.provider)}
				/>
			{/if}
		{/each}
	</SettingSection>

	{#if anyEnabled}
		<SettingSection title="Events">
			{#each categories as cat (cat.type)}
				<SettingRow label={cat.label} help={cat.hint} for="setup-event-{cat.type}">
					<Switch
						id="setup-event-{cat.type}"
						checked={pref.types.includes(cat.type)}
						disabled={busy}
						onCheckedChange={(on) => toggleCategory(cat.type, on)}
					/>
				</SettingRow>
			{/each}
			<SettingRow
				label="Minimum level"
				help="Applies to all selected channels"
				for="setup-min-severity"
			>
				<Select.Root
					type="single"
					value={pref.min_severity}
					onValueChange={(v) => (pref = { ...pref, min_severity: v ?? DEFAULT_CHANNEL_LEVEL })}
					disabled={busy}
				>
					<Select.Trigger id="setup-min-severity" size="sm" class="w-60">
						{severityLabel}
					</Select.Trigger>
					<Select.Content>
						{#each CHANNEL_LEVELS as s (s.value)}
							<Select.Item value={s.value} label={s.label}>{s.label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
		</SettingSection>
	{/if}

	{#if elsewhere}
		<div class="border-t px-4 py-2.5 text-xs text-muted-foreground">
			{elsewhere} channels are added in Settings.
		</div>
	{/if}
</Card.Root>
