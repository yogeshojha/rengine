<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { ROUTES } from '$lib/config/routes';
	import { Capability, MODE_LABELS, coerceInstanceMode, modeHas } from '$lib/config/capabilities';
	import { OAST_MODE_LABELS, OastMode } from '$lib/config/oast';
	import { FEED_STATUS_DOT, FeedStatus } from '$lib/config/threat-intel';
	import { datasetsApi } from '$lib/api/datasets';
	import { onboardingApi } from '$lib/api/onboarding';
	import { onboardingStore } from '$lib/stores/onboarding.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import * as Card from '$lib/components/ui/card/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import CheckStatus from '$lib/components/settings/check-status.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';

	import { plural } from '$lib/utilities/strings';
	import type { DatasetRead } from '$lib/types/dataset';
	import type { StepProps } from '$lib/types/onboarding';

	let { setFooter }: StepProps = $props();

	interface LinkItem {
		label: string;
		detail?: string;
		href: string;
	}

	let finishing = $state(true);
	let problem = $state('');
	let pending = $state<DatasetRead[]>([]);

	interface DoneItem {
		label: string;
		value: string;
	}

	let done = $derived.by(() => {
		const status = onboardingStore.status;
		const items: DoneItem[] = [{ label: 'Instance settings', value: 'Saved' }];
		if (status?.mode) {
			items.push({ label: 'Mode', value: MODE_LABELS[coerceInstanceMode(status.mode)] });
		}
		const s = status?.summary;
		if (s && s.integrations > 0) {
			items.push({ label: 'API keys', value: `${plural(s.integrations, 'key')} saved` });
		}
		if (s && s.platforms > 0) {
			items.push({
				label: 'Bug bounty platforms',
				value: `${plural(s.platforms, 'platform')} connected`
			});
		}
		if (s && s.oast_mode !== OastMode.OFF) {
			items.push({
				label: 'Out-of-band testing',
				value: OAST_MODE_LABELS[s.oast_mode as OastMode]
			});
		}
		if (s && s.proxies > 0) {
			items.push({ label: 'Proxy', value: `${plural(s.proxies, 'proxy', 'proxies')} saved` });
		}
		if (s?.ai_enabled) items.push({ label: 'AI analysis', value: 'On' });
		if (s && s.channels > 0) {
			items.push({ label: 'Notifications', value: `${plural(s.channels, 'channel')} added` });
		}
		items.push({ label: 'Project', value: projectsStore.activeProject?.name ?? 'Created' });
		return items;
	});

	let optional = $derived.by(() => {
		const status = onboardingStore.status;
		const s = status?.summary;
		if (!s) return [] as LinkItem[];
		const items: LinkItem[] = [];
		if (modeHas(status?.mode, Capability.BOUNTY_PLATFORMS) && s.platforms === 0) {
			items.push({ label: 'Bug bounty platforms', href: ROUTES.settings('api-keys') });
		}
		if (s.integrations === 0) items.push({ label: 'API keys', href: ROUTES.settings('api-keys') });
		if (s.oast_mode === OastMode.OFF) {
			items.push({ label: 'Out-of-band testing', href: ROUTES.callbackServer() });
		}
		if (s.proxies === 0) items.push({ label: 'Proxy', href: ROUTES.settings('proxies') });
		if (!s.ai_enabled) items.push({ label: 'AI analysis', href: ROUTES.settings('ai') });
		if (s.channels === 0) {
			items.push({ label: 'Notifications', href: ROUTES.settings('notifications') });
		}
		return items;
	});

	let later = $derived.by(() => {
		const items: LinkItem[] = [];
		if (modeHas(onboardingStore.status?.mode, Capability.PROGRAM_WATCHES)) {
			items.push({
				label: 'Program watches',
				detail: 'New in-scope names from certificate logs',
				href: ROUTES.bountyHubTab('watching')
			});
		}
		items.push(
			{ label: 'Remote control', detail: 'Commands from a chat app', href: ROUTES.remoteControl() },
			{ label: 'Agents', detail: 'MCP access for AI clients', href: ROUTES.agents() },
			{ label: 'Connectors', detail: 'Proxy traffic into the inventory', href: ROUTES.connectors() }
		);
		return items;
	});

	onMount(async () => {
		try {
			pending = (await datasetsApi.list()).filter(
				(d) => d.status !== FeedStatus.READY && d.status !== FeedStatus.STALE
			);
		} catch {
			pending = [];
		}
	});

	$effect(() => {
		setFooter({
			onNext: problem ? finish : launch,
			nextLabel: problem ? 'Retry setup' : 'Go to dashboard',
			nextLoading: finishing,
			nextLoadingLabel: 'Completing setup'
		});
	});

	onMount(() => {
		void finish();
	});

	async function finish() {
		finishing = true;
		problem = '';
		try {
			const status = await onboardingApi.complete();
			if (!status.completed) throw new Error('Setup has not finished.');
			await Promise.all([projectsStore.refresh(), onboardingStore.refresh()]);
			if (!onboardingStore.status?.completed || !projectsStore.hasFetched) {
				throw new Error('Could not verify setup. Your project is saved.');
			}
		} catch (e) {
			problem = e instanceof Error ? e.message : 'Setup not completed';
		} finally {
			finishing = false;
		}
	}

	function launch() {
		if (!finishing && !problem) void goto(ROUTES.dashboard, { replaceState: true });
	}
</script>

{#if problem}<p role="alert" class="text-sm text-destructive">{problem}</p>{/if}
<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingSection title="Configured">
		{#each done as item (item.label)}
			<SettingRow label={item.label}>
				<span class="text-sm text-muted-foreground tabular-nums">{item.value}</span>
			</SettingRow>
		{/each}
	</SettingSection>

	{#if pending.length}
		<SettingSection title="Datasets">
			{#each pending as d (d.kind)}
				<SettingRow label={d.label}>
					<CheckStatus dot={FEED_STATUS_DOT[d.status]} label={d.status_label} />
					<Button variant="outline" size="sm" href={ROUTES.arsenal()} aria-label="Open {d.label}">
						Open
					</Button>
				</SettingRow>
			{/each}
		</SettingSection>
	{/if}

	{#if optional.length}
		<SettingSection title="Not configured">
			{#each optional as item (item.label)}
				<SettingRow label={item.label}>
					<Button variant="outline" size="sm" href={item.href} aria-label="Open {item.label}">
						Open
					</Button>
				</SettingRow>
			{/each}
		</SettingSection>
	{/if}

	<SettingSection title="Set up on their own pages">
		{#each later as item (item.label)}
			<SettingRow label={item.label} help={item.detail}>
				<Button variant="outline" size="sm" href={item.href} aria-label="Open {item.label}">
					Open
				</Button>
			</SettingRow>
		{/each}
	</SettingSection>
</Card.Root>
