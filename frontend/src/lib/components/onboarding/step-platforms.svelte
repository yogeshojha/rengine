<script lang="ts">
	import * as Card from '$lib/components/ui/card/index.js';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import CheckStatus from '$lib/components/settings/check-status.svelte';
	import { formatCount } from '$lib/utilities/numbers';
	import { lowerFirst } from '$lib/utilities/strings';
	import { externalHref } from '$lib/utilities/links';
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as Select from '$lib/components/ui/select/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import { apiKeysApi } from '$lib/api/api-keys';
	import { accountMeta } from '$lib/config/api-keys';
	import { bountyProgramsApi } from '$lib/api/bounty-programs';
	import { SYNC_INTERVAL_LABELS } from '$lib/config/bounty-programs';
	import type { APIProvider, ProviderInfo } from '$lib/types/api-key';
	import type { BountySettings, PlatformCount } from '$lib/types/bounty-program';
	import type { StepProps } from '$lib/types/onboarding';

	let { next, setFooter }: StepProps = $props();

	interface Draft {
		username: string;
		token: string;
		connecting: boolean;
		error: string | null;
		result: string | null;
		syncFailed: boolean;
		syncing: boolean;
	}

	let settings = $state<BountySettings | null>(null);
	let providers = $state<ProviderInfo[]>([]);
	let loading = $state(true);
	let loadError = $state<string | null>(null);
	let drafts = $state<Record<string, Draft>>({});
	let busy = $state(false);
	let savingInterval = $state(false);

	const connectable = $derived(
		(settings?.platforms ?? []).filter(
			(p) => p.api_provider && providers.some((i) => i.provider === p.api_provider)
		)
	);

	function providerOf(p: PlatformCount): ProviderInfo | undefined {
		return providers.find((i) => i.provider === p.api_provider);
	}

	function blank(): Draft {
		return {
			username: '',
			token: '',
			connecting: false,
			error: null,
			result: null,
			syncFailed: false,
			syncing: false
		};
	}

	async function load() {
		loading = true;
		try {
			[settings, providers] = await Promise.all([
				bountyProgramsApi.settings(),
				apiKeysApi.listProviders()
			]);
			for (const p of settings.platforms) drafts[p.platform] ??= blank();
			loadError = null;
		} catch (e) {
			loadError = e instanceof Error ? e.message : 'Platforms not loaded';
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
			nextLoadingLabel: 'Connecting',
			canSkip: true
		});
	});

	function filled(p: PlatformCount): boolean {
		const d = drafts[p.platform];
		if (!d || p.configured || !d.token.trim()) return false;
		return !providerOf(p)?.account?.required || !!d.username.trim();
	}

	async function connect(p: PlatformCount): Promise<boolean> {
		const provider = providerOf(p);
		const d = drafts[p.platform];
		if (!provider || !d) return false;
		if (provider.account?.required && !d.username.trim()) {
			d.error = `${p.label} requires the ${lowerFirst(provider.account.label)}.`;
			return false;
		}
		d.connecting = true;
		d.error = null;
		let untested: string | null = null;
		try {
			const key = await apiKeysApi.create({
				provider: provider.provider as APIProvider,
				key_value: d.token.trim(),
				...accountMeta(provider.account, d.username)
			});
			untested = key.id;
			const test = await apiKeysApi.test(key.id);
			untested = null;
			if (!test.success) {
				await apiKeysApi.delete(key.id).catch(() => {});
				d.error = test.message;
				return false;
			}
			d.result = test.message;
			d.token = '';
			await startSync(p);
			settings = await bountyProgramsApi.settings();
			return true;
		} catch (e) {
			if (untested) await apiKeysApi.delete(untested).catch(() => {});
			d.error = e instanceof Error ? e.message : `${p.label} not connected.`;
			return false;
		} finally {
			d.connecting = false;
		}
	}

	async function startSync(p: PlatformCount) {
		const d = drafts[p.platform];
		if (!d) return;
		d.syncing = true;
		try {
			await bountyProgramsApi.sync(true, p.platform);
			d.syncFailed = false;
		} catch {
			d.syncFailed = true;
		} finally {
			d.syncing = false;
		}
	}

	async function saveInterval(value: string) {
		savingInterval = true;
		try {
			settings = await bountyProgramsApi.saveSettings({ sync_interval: value });
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Sync interval not saved');
		} finally {
			savingInterval = false;
		}
	}

	async function handleNext() {
		busy = true;
		try {
			for (const p of connectable.filter(filled)) {
				if (!(await connect(p))) return;
			}
			next();
		} finally {
			busy = false;
		}
	}
</script>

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
	<EmptyState compact icon={TriangleAlertIcon} title="Platforms not loaded" description={loadError}>
		<Button size="sm" variant="outline" onclick={() => load()}>Retry</Button>
	</EmptyState>
{:else if settings}
	<Card.Root class="gap-0 overflow-hidden py-0">
		{#each connectable as p (p.platform)}
			{@const provider = providerOf(p)}
			{@const d = drafts[p.platform]}
			<SettingSection title={p.label}>
				{#snippet aside()}
					{#if provider?.docs_url && !p.configured}
						<a
							href={externalHref(provider.docs_url)}
							target="_blank"
							rel="noopener noreferrer"
							class="hit-24 inline-flex items-center gap-1 transition-colors hover:text-foreground"
						>
							Get API key
							<ExternalLinkIcon class="size-3" />
						</a>
					{/if}
				{/snippet}
				{#if p.configured}
					<SettingRow label="Connection" help={d?.result ?? p.note}>
						{#if p.programs > 0}
							<span class="text-xs text-muted-foreground tabular-nums">
								{formatCount(p.programs)} programs{#if p.private_programs > 0}
									· {formatCount(p.private_programs)} private{/if}
							</span>
						{:else if d?.syncFailed}
							<span class="text-xs text-destructive">Program sync not started</span>
							<LoadingButton
								size="sm"
								variant="outline"
								loading={d.syncing}
								loadingLabel="Retrying"
								disabled={busy}
								onclick={() => startSync(p)}
							>
								Retry
							</LoadingButton>
						{:else}
							<span class="text-xs text-muted-foreground">Program sync started</span>
						{/if}
						<CheckStatus check="ok" label="Connected" />
					</SettingRow>
				{:else if d}
					{#if provider?.account}
						<SettingRow label={provider.account.label} for="setup-platform-account-{p.platform}">
							<Input
								id="setup-platform-account-{p.platform}"
								bind:value={d.username}
								autocomplete="off"
								spellcheck={false}
								class="h-8 w-60"
								disabled={d.connecting || busy}
							/>
						</SettingRow>
					{/if}
					<SettingRow label="API key" help={p.note} for="setup-platform-key-{p.platform}">
						<div class="w-60">
							<PasswordField
								id="setup-platform-key-{p.platform}"
								noun="{p.label} key"
								autocomplete="off"
								class="h-8"
								mono
								disabled={d.connecting || busy}
								bind:value={d.token}
							/>
						</div>
					</SettingRow>
					<SettingRow label="Connection" error={d.error}>
						{#if !d.connecting}
							<CheckStatus check="untested" label="Not connected" muted />
						{/if}
						<LoadingButton
							variant="outline"
							size="sm"
							loading={d.connecting}
							loadingLabel="Connecting"
							disabled={!filled(p) || busy}
							onclick={() => connect(p)}
						>
							Connect
						</LoadingButton>
					</SettingRow>
				{/if}
			</SettingSection>
		{/each}
		<SettingSection title="Sync">
			<SettingRow
				label="Program sync"
				help="Scope from connected platforms"
				for="setup-program-sync"
			>
				<Select.Root
					type="single"
					value={settings.sync_interval}
					onValueChange={(v) => v && saveInterval(v)}
					disabled={savingInterval}
				>
					<Select.Trigger id="setup-program-sync" size="sm" class="w-60">
						{SYNC_INTERVAL_LABELS[settings.sync_interval] ?? settings.sync_interval}
					</Select.Trigger>
					<Select.Content>
						{#each Object.entries(SYNC_INTERVAL_LABELS) as [value, label] (value)}
							<Select.Item {value} {label}>{label}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
		</SettingSection>
	</Card.Root>
{/if}
