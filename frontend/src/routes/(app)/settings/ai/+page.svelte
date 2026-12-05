<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { page } from '$app/state';
	import { replaceState } from '$app/navigation';
	import RotateCwIcon from '@lucide/svelte/icons/rotate-cw';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import * as Card from '$lib/components/ui/card/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import AiProvidersPanel from '$lib/components/settings/ai-providers-panel.svelte';
	import AiUsageSheet from '$lib/components/settings/ai-usage-sheet.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import { ai } from '$lib/stores/ai.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { formatCost, unpricedLabel } from '$lib/config/ai';
	import { AI_USAGE_PANEL, PANEL_PARAM, routeLabels } from '$lib/config/routes';
	import { formatShortDate } from '$lib/utilities/dates';
	import { pageTitle } from '$lib/utilities/page-title';

	let usageOpen = $state(page.url.searchParams.get(PANEL_PARAM) === AI_USAGE_PANEL);
	let settled = $state(ai.hasFetched);

	const status = $derived(ai.status);
	const catalog = $derived(ai.catalog);
	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	const usage = $derived(status?.usage ?? null);
	const spend = $derived.by(() => {
		if (!usage?.calls) return 'No calls';
		const calls = `${formatCount(usage.calls)} ${usage.calls === 1 ? 'call' : 'calls'}`;
		const unpriced = unpricedLabel(usage.unpriced);
		return [usage.cost_usd === null ? null : formatCost(usage.cost_usd), calls, unpriced]
			.filter(Boolean)
			.join(' · ');
	});

	function load() {
		void ai.fetch(true).finally(() => (settled = true));
	}

	$effect(() => {
		untrack(load);
	});

	$effect(() => {
		if (usageOpen) return;
		const params = untrack(() => new URLSearchParams(page.url.searchParams));
		if (params.get(PANEL_PARAM) !== AI_USAGE_PANEL) return;
		params.delete(PANEL_PARAM);
		const qs = params.toString();
		try {
			replaceState(qs ? `?${qs}` : location.pathname, {});
		} catch {}
	});

	const inUse = $derived(ai.connections.find((c) => c.in_use) ?? null);
	const blocked = $derived.by(() => {
		if (!status || status.enabled || status.configured) return '';
		if (!ai.connections.length) return 'No provider';
		return inUse ? 'Provider in use is incomplete' : 'No provider in use';
	});

	async function setEnabled(value: boolean) {
		if (await ai.save({ enabled: value })) toast.success(value ? 'AI enabled' : 'AI disabled');
	}

	async function setFeature(key: string, label: string, value: boolean) {
		if (await ai.save({ features: { [key]: value } })) {
			toast.success(`${label} ${value ? 'enabled' : 'disabled'}`);
		}
	}
</script>

<svelte:head><title>{pageTitle(routeLabels.ai)}</title></svelte:head>

{#if !status && (!settled || ai.isLoading)}
	<Card.Root class="gap-3 p-4">
		<Skeleton class="h-4 w-24" />
		<Skeleton class="h-9 w-full" />
		<Skeleton class="h-9 w-full" />
	</Card.Root>
{:else if !status}
	<EmptyState compact icon={TriangleAlertIcon} title="AI settings not loaded">
		<Button variant="outline" size="sm" onclick={() => load()}>
			<RotateCwIcon class="size-3.5" />
			Retry
		</Button>
	</EmptyState>
{:else}
	<Card.Root class="gap-0 overflow-hidden py-0">
		<SettingRow
			label="AI"
			help="Features call the provider in use"
			for="ai-enabled"
			class="border-t-0"
		>
			{#if blocked}
				<span class="text-xs text-muted-foreground">{blocked}</span>
			{/if}
			<Switch
				id="ai-enabled"
				checked={status.enabled}
				disabled={!isAdmin || ai.isSaving || !!blocked}
				onCheckedChange={setEnabled}
			/>
		</SettingRow>

		<SettingSection id="ai-connection" title="Providers" class="border-t">
			<AiProvidersPanel />
		</SettingSection>

		<SettingSection id="ai-features" title="Features">
			{#snippet aside()}
				{#if !status.enabled}AI is off{/if}
			{/snippet}
			{#each catalog?.features ?? [] as feature (feature.key)}
				<SettingRow label={feature.label} help={feature.help} for="ai-feature-{feature.key}">
					<Switch
						id="ai-feature-{feature.key}"
						checked={status.features[feature.key] ?? feature.default}
						disabled={!isAdmin || ai.isSaving || !status.enabled}
						onCheckedChange={(v) => setFeature(feature.key, feature.label, v)}
					/>
				</SettingRow>
			{/each}
		</SettingSection>

		<SettingSection title="Usage">
			<SettingRow
				label="Calls"
				help={usage?.since ? `Since ${formatShortDate(usage.since)}` : undefined}
			>
				<span class="text-sm text-muted-foreground tabular-nums">{spend}</span>
				<Button variant="outline" size="sm" onclick={() => (usageOpen = true)}>View</Button>
			</SettingRow>
		</SettingSection>

		{#if !isAdmin}
			<div class="border-t px-4 py-2.5 text-xs text-muted-foreground">
				Editable by administrators.
			</div>
		{/if}
	</Card.Root>
{/if}

<AiUsageSheet bind:open={usageOpen} />
