<script lang="ts">
	import { onMount } from 'svelte';
	import { Input } from '$lib/components/ui/input/index.js';
	import * as Card from '$lib/components/ui/card/index.js';
	import * as Select from '$lib/components/ui/select/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import SettingTest, { type TestResult } from '$lib/components/settings/setting-test.svelte';
	import ModelPicker from '$lib/components/settings/model-picker.svelte';
	import { toast } from 'svelte-sonner';
	import { aiApi } from '$lib/api/ai';
	import { ai } from '$lib/stores/ai.svelte';
	import type { AiConnection, AiModelsRequest } from '$lib/types/ai';
	import type { StepProps } from '$lib/types/onboarding';

	let { next, setFooter }: StepProps = $props();

	const SERVER_URL = /^https?:\/\/[^/\s]+/i;

	let enabled = $state(false);
	let provider = $state('');
	let apiKey = $state('');
	let model = $state('');
	let baseUrl = $state('');
	let features = $state<Record<string, boolean>>({});
	let testing = $state(false);
	let tested = $state<TestResult | null>(null);
	let saving = $state(false);
	let saved = $state<AiConnection | null>(null);

	const catalog = $derived(ai.catalog);
	const spec = $derived(ai.provider(provider));
	const serverUrl = $derived(spec?.needs_base_url ? baseUrl.trim() : '');
	const freshKey = $derived(apiKey.trim());
	const keyStored = $derived(
		!!saved?.key_masked &&
			saved.provider === provider &&
			(saved.base_url ?? '') === serverUrl.replace(/\/+$/, '')
	);
	const keyMissing = $derived(!!spec && !spec.key_optional && !freshKey && !keyStored);
	const reuse = $derived(saved && keyStored && !freshKey ? { connection_id: saved.id } : {});

	const request = $derived.by((): AiModelsRequest | null => {
		if (!spec || keyMissing) return null;
		if (spec.needs_base_url && !SERVER_URL.test(serverUrl)) return null;
		return {
			provider,
			...(serverUrl ? { base_url: serverUrl } : {}),
			...(freshKey ? { api_key: freshKey } : {}),
			...reuse
		};
	});

	onMount(async () => {
		const [, step] = await Promise.all([ai.fetch(true), aiApi.onboarding().catch(() => null)]);
		const loaded = ai.catalog;
		if (!loaded) return;
		saved = step?.connection ?? null;
		enabled = step?.enabled ?? false;
		provider = saved?.provider ?? loaded.providers[0]?.key ?? '';
		model = saved?.model ?? ai.provider(provider)?.default_model ?? '';
		baseUrl = saved?.base_url ?? '';
		features = Object.fromEntries(
			loaded.features.map((f) => [f.key, step?.features[f.key] ?? f.default])
		);
	});

	$effect(() => {
		setFooter({
			onNext: handleNext,
			nextLabel: 'Continue',
			nextLoading: saving,
			nextDisabled: testing,
			canSkip: true
		});
	});

	function selectProvider(v: string) {
		if (!v || v === provider) return;
		provider = v;
		model = ai.provider(v)?.default_model ?? '';
		tested = null;
	}

	async function handleTest() {
		testing = true;
		tested = null;
		const result = await ai.test({
			provider,
			model: model.trim() || undefined,
			...(serverUrl ? { base_url: serverUrl } : {}),
			...(freshKey ? { api_key: freshKey } : {}),
			...reuse
		});
		testing = false;
		if (result) tested = { ok: result.success, message: result.message };
	}

	async function handleNext() {
		if (enabled && spec?.needs_base_url && !serverUrl) {
			toast.error('Server URL is required');
			return;
		}
		if (enabled && keyMissing) {
			toast.error('API key is required');
			return;
		}
		if (enabled && !model.trim()) {
			toast.error('Choose a model');
			return;
		}
		saving = true;
		try {
			const step = await aiApi.saveOnboarding(
				enabled
					? {
							enabled: true,
							provider,
							model: model.trim(),
							features,
							...(serverUrl ? { base_url: serverUrl } : {}),
							...(freshKey ? { api_key: freshKey } : {})
						}
					: { enabled: false }
			);
			saved = step.connection;
			apiKey = '';
			void ai.fetch(true);
			if (saved?.in_use && !saved.last_test_at) void ai.check(saved.id);
			next();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'AI settings not saved');
		} finally {
			saving = false;
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingRow
		label="AI"
		help="Targets, findings and scan context are sent to the provider in use"
		for="ai-enabled"
		class="border-t-0"
	>
		<Switch
			id="ai-enabled"
			checked={enabled}
			disabled={saving || !catalog}
			onCheckedChange={(on) => (enabled = on)}
		/>
	</SettingRow>

	{#if enabled && catalog}
		<SettingRow label="Provider" help={spec?.help || undefined} for="setup-ai-provider">
			<Select.Root type="single" value={provider} onValueChange={selectProvider} disabled={saving}>
				<Select.Trigger id="setup-ai-provider" size="sm" class="w-60">
					{spec?.label ?? ''}
				</Select.Trigger>
				<Select.Content>
					{#each catalog.providers as p (p.key)}
						<Select.Item value={p.key} label={p.label}>{p.label}</Select.Item>
					{/each}
				</Select.Content>
			</Select.Root>
		</SettingRow>
		{#if spec?.needs_base_url}
			<SettingRow label="Server URL" help={spec.base_url_hint || undefined} for="setup-ai-server">
				<Input
					id="setup-ai-server"
					bind:value={baseUrl}
					placeholder="https://"
					autocomplete="off"
					spellcheck={false}
					class="h-8 w-60 font-mono text-xs"
					disabled={saving}
				/>
			</SettingRow>
		{/if}
		<SettingRow
			label="API key"
			help={spec?.key_optional ? 'Optional' : undefined}
			for="setup-ai-key"
		>
			<div class="w-60">
				<PasswordField
					id="setup-ai-key"
					noun="key"
					autocomplete="off"
					placeholder={keyStored ? (saved?.key_masked ?? '') : (spec?.key_hint ?? '')}
					class="h-8"
					mono
					disabled={saving}
					bind:value={apiKey}
				/>
			</div>
		</SettingRow>
		<SettingRow label="Model" for="setup-ai-model">
			<div class="w-60">
				<ModelPicker
					id="setup-ai-model"
					compact
					{provider}
					{request}
					bind:value={model}
					disabled={saving}
				/>
			</div>
		</SettingRow>
		<SettingTest result={tested} {testing} disabled={saving} onTest={handleTest} />

		<SettingSection title="Features">
			{#each catalog.features as f (f.key)}
				<SettingRow label={f.label} help={f.help} for="setup-ai-feature-{f.key}">
					<Switch
						id="setup-ai-feature-{f.key}"
						checked={features[f.key]}
						disabled={saving}
						onCheckedChange={(on) => (features = { ...features, [f.key]: on })}
					/>
				</SettingRow>
			{/each}
		</SettingSection>
	{/if}
</Card.Root>
