<script lang="ts">
	import { pageTitle } from '$lib/utilities/page-title';
	import { page } from '$app/state';
	import { replaceState } from '$app/navigation';
	import { browser } from '$app/environment';
	import { untrack, type Component } from 'svelte';
	import ShieldAlertIcon from '@lucide/svelte/icons/shield-alert';
	import WholeWordIcon from '@lucide/svelte/icons/whole-word';
	import FlameIcon from '@lucide/svelte/icons/flame';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import PageHeader from '$lib/components/page-header.svelte';
	import SectionTabs from '$lib/components/section-tabs.svelte';
	import NucleiLibrary from '$lib/components/arsenal/nuclei-library.svelte';
	import WordlistLibrary from '$lib/components/arsenal/wordlist-library.svelte';
	import ThreatIntelLibrary from '$lib/components/arsenal/threat-intel-library.svelte';
	import { ARSENAL_TABS, routeLabels, type ArsenalTab } from '$lib/config/routes';
	import type { IconComponent } from '$lib/config/icons';

	const TAB_META: Record<ArsenalTab, { label: string; icon: IconComponent; panel: Component }> = {
		nuclei: { label: 'Nuclei', icon: ShieldAlertIcon, panel: NucleiLibrary },
		wordlists: { label: 'Wordlists', icon: WholeWordIcon, panel: WordlistLibrary },
		'threat-intel': { label: 'Threat intel', icon: FlameIcon, panel: ThreatIntelLibrary }
	};

	const TABS = ARSENAL_TABS.map((tab) => ({
		value: tab,
		label: TAB_META[tab].label,
		icon: TAB_META[tab].icon
	}));

	const DEFAULT_TAB = ARSENAL_TABS[0];
	const validTabs = new Set<string>(ARSENAL_TABS);

	const initialTab =
		new URLSearchParams(browser ? location.search : page.url.search).get('tab') ?? DEFAULT_TAB;
	let activeTab = $state<ArsenalTab>(
		validTabs.has(initialTab) ? (initialTab as ArsenalTab) : DEFAULT_TAB
	);

	$effect(() => {
		const tab = activeTab;
		if (!browser) return;
		const params = untrack(() => new URLSearchParams(location.search));
		if (tab === DEFAULT_TAB) params.delete('tab');
		else params.set('tab', tab);
		const qs = params.toString();
		try {
			replaceState(qs ? `?${qs}` : location.pathname, {});
		} catch {
			// ignore
		}
	});
</script>

<svelte:head><title>{pageTitle(routeLabels.arsenal)}</title></svelte:head>

<div class="flex flex-col gap-6">
	<PageHeader title={routeLabels.arsenal} description="Nuclei templates, wordlists and feeds" />

	<Tabs.Root
		class="gap-6"
		value={activeTab}
		onValueChange={(v) => {
			if (v) activeTab = v as ArsenalTab;
		}}
	>
		<SectionTabs tabs={TABS} />

		{#each ARSENAL_TABS as tab (tab)}
			{@const Panel = TAB_META[tab].panel}
			<Tabs.Content value={tab}>
				{#if tab === 'nuclei'}
					<NucleiLibrary active={activeTab === tab} />
				{:else}
					<Panel />
				{/if}
			</Tabs.Content>
		{/each}
	</Tabs.Root>
</div>
