<script lang="ts">
	import * as Card from '$lib/components/ui/card/index.js';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import { onMount } from 'svelte';
	import { Input } from '$lib/components/ui/input/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { apiKeysApi } from '$lib/api/api-keys';
	import { ApiError } from '$lib/api/client';
	import type { ProviderInfo } from '$lib/types/api-key';
	import { RECON_GROUPS, accountMeta, type ProviderGroup } from '$lib/config/api-keys';
	import { lowerFirst, plural } from '$lib/utilities/strings';
	import { toast } from 'svelte-sonner';
	import type { StepProps } from '$lib/types/onboarding';
	import PlugIcon from '@lucide/svelte/icons/plug';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import { Button } from '$lib/components/ui/button/index.js';

	let { setFooter, next }: StepProps = $props();

	let providers = $state<ProviderInfo[]>([]);
	let loading = $state(true);
	let loadError = $state<string | null>(null);
	let keys = $state<Record<string, string>>({});
	let accounts = $state<Record<string, string>>({});
	let busy = $state(false);

	const groups = $derived(
		RECON_GROUPS.map((group) => ({
			group,
			items: providers.filter((p) => p.group === group)
		})).filter((g) => g.items.length > 0)
	);

	async function load() {
		loading = true;
		try {
			providers = (await apiKeysApi.listProviders()).filter(
				(p) => p.setup && !p.configured && RECON_GROUPS.includes(p.group as ProviderGroup)
			);
			loadError = null;
		} catch (e) {
			loadError = e instanceof Error ? e.message : 'API keys not loaded';
		} finally {
			loading = false;
		}
	}

	onMount(load);

	$effect(() => {
		setFooter({ onNext: handleNext, nextLabel: 'Continue', nextLoading: busy, canSkip: true });
	});

	function isAlreadyExists(e: unknown): boolean {
		return e instanceof ApiError && e.status === 409;
	}

	async function createKey(p: ProviderInfo, keyValue: string): Promise<boolean> {
		try {
			await apiKeysApi.create({
				provider: p.provider,
				key_value: keyValue,
				...accountMeta(p.account, accounts[p.provider] ?? '')
			});
			return true;
		} catch (e) {
			if (isAlreadyExists(e)) return true;
			toast.error(e instanceof Error ? e.message : `${p.name} key not saved`);
			return false;
		}
	}

	async function handleNext() {
		busy = true;
		try {
			let saved = 0;
			let ok = true;
			for (const p of providers) {
				const v = (keys[p.provider] ?? '').trim();
				if (!v) continue;
				if (p.account?.required && !(accounts[p.provider] ?? '').trim()) {
					toast.error(`${p.name} requires the ${lowerFirst(p.account.label)}`);
					ok = false;
					continue;
				}
				if (await createKey(p, v)) saved++;
				else ok = false;
			}
			if (!ok) return;
			if (saved > 0) toast.success(`${plural(saved, 'API key')} saved`);
			next();
		} finally {
			busy = false;
		}
	}
</script>

{#if loading}
	<Card.Root class="gap-0 overflow-hidden py-0">
		{#each [0, 1, 2, 3] as i (i)}
			<div class="border-t border-border/60 px-4 py-3 first:border-t-0">
				<Skeleton class="h-4 w-40" />
				<Skeleton class="mt-1.5 h-3 w-64 max-w-full" />
			</div>
		{/each}
	</Card.Root>
{:else if loadError}
	<EmptyState compact icon={TriangleAlertIcon} title="API keys not loaded" description={loadError}>
		<Button size="sm" variant="outline" onclick={() => load()}>Retry</Button>
	</EmptyState>
{:else if providers.length === 0}
	<EmptyState compact icon={PlugIcon} title="API keys saved" />
{:else}
	<Card.Root class="gap-0 overflow-hidden py-0">
		{#each groups as g (g.group)}
			<SettingSection title={g.items[0].group_label}>
				{#each g.items as p (p.provider)}
					<SettingRow
						label={p.name}
						for="setup-key-{p.provider}"
						docs={p.docs_url}
						help={p.description}
					>
						<div class="w-60">
							<PasswordField
								id="setup-key-{p.provider}"
								noun="{p.name} key"
								autocomplete="off"
								placeholder="API key"
								class="h-8"
								mono
								disabled={busy}
								bind:value={keys[p.provider]}
							/>
						</div>
					</SettingRow>
					{#if p.account}
						<SettingRow
							label="{p.name} {lowerFirst(p.account.label)}"
							for="setup-account-{p.provider}"
						>
							<Input
								id="setup-account-{p.provider}"
								bind:value={accounts[p.provider]}
								placeholder={p.account.default ?? undefined}
								autocomplete="off"
								spellcheck={false}
								class="h-8 w-60"
								disabled={busy}
							/>
						</SettingRow>
					{/if}
				{/each}
			</SettingSection>
		{/each}
	</Card.Root>
{/if}
