<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as Card from '$lib/components/ui/card/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingChoice, { type ChoiceOption } from '$lib/components/settings/setting-choice.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import SettingTest from '$lib/components/settings/setting-test.svelte';
	import { apiKeysApi } from '$lib/api/api-keys';
	import { oastApi } from '$lib/api/oast';
	import {
		OAST_MODES,
		OAST_MODE_HELP,
		OAST_MODE_LABELS,
		OastMode,
		PUBLIC_ACK
	} from '$lib/config/oast';
	import { APIProvider } from '$lib/types/api-key';
	import type { OastRead, OastTest } from '$lib/types/oast';
	import type { StepProps } from '$lib/types/onboarding';

	let { next, setFooter }: StepProps = $props();

	let settings = $state<OastRead | null>(null);
	let loading = $state(true);
	let loadError = $state<string | null>(null);
	let mode = $state<OastMode>(OastMode.OFF);
	let server = $state('');
	let token = $state('');
	let acknowledged = $state(false);
	let busy = $state(false);
	let testing = $state(false);
	let result = $state<OastTest | null>(null);
	let serverError = $state<string | null>(null);

	const MODES: ChoiceOption<OastMode>[] = OAST_MODES.map((option) => ({
		value: option,
		label: OAST_MODE_LABELS[option],
		help: OAST_MODE_HELP[option]
	}));

	const tested = $derived(result ? { ok: result.ok, message: result.detail } : null);

	const blocked = $derived(
		mode === OastMode.SELF_HOSTED && !server.trim()
			? 'Server domain not set'
			: mode === OastMode.PUBLIC && !acknowledged
				? 'Public callback consent required'
				: null
	);

	async function load() {
		loading = true;
		try {
			const row = await oastApi.get();
			settings = row;
			mode = row.mode as OastMode;
			server = row.server ?? '';
			acknowledged = row.public_acknowledged;
			loadError = null;
		} catch (e) {
			loadError = e instanceof Error ? e.message : 'Out-of-band settings not loaded';
		} finally {
			loading = false;
		}
	}

	onMount(load);

	$effect(() => {
		setFooter({
			onNext: handleNext,
			nextLabel: 'Continue',
			nextLoading: busy,
			nextDisabled: !!blocked || !!loadError,
			canSkip: true
		});
	});

	async function save(): Promise<boolean> {
		serverError = null;
		try {
			settings = await oastApi.update({
				mode,
				...(mode === OastMode.SELF_HOSTED ? { server: server.trim() } : {}),
				...(mode === OastMode.PUBLIC ? { public_acknowledged: acknowledged } : {})
			});
			if (mode === OastMode.SELF_HOSTED && token.trim()) {
				await apiKeysApi.upsert(APIProvider.INTERACTSH, token.trim());
				token = '';
				settings = await oastApi.get();
			}
			return true;
		} catch (e) {
			const message = e instanceof Error ? e.message : 'Out-of-band settings not saved';
			if (mode === OastMode.SELF_HOSTED) serverError = message;
			else toast.error(message);
			return false;
		}
	}

	async function test() {
		testing = true;
		result = null;
		try {
			if (await save()) result = await oastApi.test();
		} catch (e) {
			result = {
				ok: false,
				detail: e instanceof Error ? e.message : 'Request failed.',
				address: null,
				status_code: null
			};
		} finally {
			testing = false;
		}
	}

	async function handleNext() {
		busy = true;
		try {
			if (await save()) next();
		} finally {
			busy = false;
		}
	}
</script>

{#snippet testRow()}
	<SettingTest
		action="Test server"
		okLabel="Answered"
		help={blocked ?? undefined}
		result={tested}
		{testing}
		disabled={!!blocked || busy}
		onTest={test}
	/>
{/snippet}

{#if loading}
	<Card.Root class="gap-0 overflow-hidden py-0">
		{#each [0, 1, 2] as i (i)}
			<div class="border-t border-border/60 px-4 py-3 first:border-t-0">
				<Skeleton class="h-4 w-40" />
				<Skeleton class="mt-1.5 h-3 w-64 max-w-full" />
			</div>
		{/each}
	</Card.Root>
{:else if loadError}
	<EmptyState
		compact
		icon={TriangleAlertIcon}
		title="Out-of-band settings not loaded"
		description={loadError}
	>
		<Button size="sm" variant="outline" onclick={() => load()}>Retry</Button>
	</EmptyState>
{:else if settings}
	<Card.Root class="gap-0 overflow-hidden py-0">
		<SettingChoice
			label="Out-of-band mode"
			value={mode}
			options={MODES}
			disabled={busy}
			onChange={(option) => {
				mode = option;
				result = null;
			}}
		/>
		{#if mode === OastMode.SELF_HOSTED}
			<SettingSection title="Server">
				<SettingRow label="Server domain" for="setup-oast-server" error={serverError}>
					<Input
						id="setup-oast-server"
						bind:value={server}
						placeholder="oast.example.com"
						autocomplete="off"
						spellcheck={false}
						class="h-8 w-60"
						disabled={busy}
						aria-invalid={!!serverError}
						oninput={() => (serverError = null)}
					/>
				</SettingRow>
				<SettingRow
					label="Token"
					help="A server without authentication needs no token"
					for="setup-oast-token"
				>
					<div class="w-60">
						<PasswordField
							id="setup-oast-token"
							noun="token"
							autocomplete="off"
							placeholder={settings.token_set ? 'Saved' : undefined}
							class="h-8"
							disabled={busy}
							bind:value={token}
						/>
					</div>
				</SettingRow>
				{@render testRow()}
			</SettingSection>
		{:else if mode === OastMode.PUBLIC}
			<SettingSection title="Public server">
				<SettingRow
					label="Allow public callbacks for all scans"
					help={PUBLIC_ACK}
					for="setup-oast-ack"
				>
					<Switch
						id="setup-oast-ack"
						checked={acknowledged}
						disabled={busy}
						onCheckedChange={(on) => (acknowledged = on)}
					/>
				</SettingRow>
				{@render testRow()}
			</SettingSection>
		{/if}
		{#if settings.checks}
			<div class="border-t px-4 py-2.5 text-xs text-muted-foreground tabular-nums">
				Templates requiring a callback · {formatCount(settings.checks)}
			</div>
		{/if}
	</Card.Root>
{/if}
