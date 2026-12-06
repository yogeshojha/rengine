<script lang="ts">
	import { pageTitle } from '$lib/utilities/page-title';
	import { page } from '$app/state';
	import { goto, replaceState } from '$app/navigation';
	import { browser } from '$app/environment';
	import { untrack } from 'svelte';
	import ListFilterIcon from '@lucide/svelte/icons/list-filter';
	import EyeOffIcon from '@lucide/svelte/icons/eye-off';
	import ScanEyeIcon from '@lucide/svelte/icons/scan-eye';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import PageHeader from '$lib/components/page-header.svelte';
	import SectionTabs from '$lib/components/section-tabs.svelte';
	import RulesPanel from '$lib/components/interest/rules-panel.svelte';
	import DismissedPanel from '$lib/components/interest/dismissed-panel.svelte';
	import ExposuresTable from '$lib/components/scans/results/interesting/interesting-table.svelte';
	import ScopeBar from '$lib/components/dashboard/scope-bar.svelte';
	import NotScanned from '$lib/components/surface/not-scanned.svelte';
	import { surfaceStore } from '$lib/stores/surface.svelte';
	import { SurfaceDimension } from '$lib/config/surface';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { EXPOSURE_TABS, routeLabels, type ExposureTab } from '$lib/config/routes';
	import { EXPOSURE_PARAMS } from '$lib/config/interest';
	import type { IconComponent } from '$lib/config/icons';
	import { scopeFromParams, scopeToParams } from '$lib/utilities/dashboard-scope';
	import { isScoped, type TargetScope } from '$lib/utilities/surface-scope';

	const TAB_META: Record<ExposureTab, { label: string; icon: IconComponent }> = {
		exposures: { label: 'Exposures', icon: ScanEyeIcon },
		rules: { label: 'Rules', icon: ListFilterIcon },
		dismissed: { label: 'Dismissed', icon: EyeOffIcon }
	};

	const TABS = EXPOSURE_TABS.map((tab) => ({
		value: tab,
		label: TAB_META[tab].label,
		icon: TAB_META[tab].icon
	}));

	const DEFAULT_TAB = EXPOSURE_TABS[0];
	const validTabs = new Set<string>(EXPOSURE_TABS);

	const initialTab = page.url.searchParams.get('tab') ?? DEFAULT_TAB;
	let activeTab = $state<ExposureTab>(
		validTabs.has(initialTab) ? (initialTab as ExposureTab) : DEFAULT_TAB
	);
	let projectId = $derived(projectsStore.activeProject?.id ?? '');
	let scope = $derived(scopeFromParams(page.url.searchParams));
	let initialBand = $derived(page.url.searchParams.get(EXPOSURE_PARAMS.band));
	let initialKinds = $derived(page.url.searchParams.getAll(EXPOSURE_PARAMS.kind).filter(Boolean));
	let filterKey = $derived(JSON.stringify([projectId, scope, initialBand, initialKinds]));

	let coverage = $derived(surfaceStore.coverage(SurfaceDimension.WEB_ASSETS));
	let unscanned = $derived(coverage !== null && coverage.targets_covered === 0);

	$effect(() => {
		const id = projectId;
		if (!id) return;
		untrack(() => void surfaceStore.load(id, true));
	});

	function setScope(next: TargetScope) {
		const params = scopeToParams(page.url.searchParams, next);
		const qs = params.toString();
		void goto(qs ? `?${qs}` : page.url.pathname, { keepFocus: true, noScroll: true });
	}

	let lastProject = '';
	$effect(() => {
		const pid = projectId;
		untrack(() => {
			if (lastProject && pid && lastProject !== pid && isScoped(scope)) setScope({});
			if (pid) lastProject = pid;
		});
	});

	$effect(() => {
		const tab = activeTab;
		if (!browser) return;
		const params = untrack(() => new URLSearchParams(page.url.searchParams));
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

<svelte:head><title>{pageTitle(routeLabels.exposures)}</title></svelte:head>

<div class="flex flex-col gap-6">
	<PageHeader
		title={routeLabels.exposures}
		description="Admin panels, remote access and staging web assets"
	/>

	<Tabs.Root
		class="gap-6"
		value={activeTab}
		onValueChange={(v) => {
			if (v) activeTab = v as ExposureTab;
		}}
	>
		<SectionTabs tabs={TABS} />

		<Tabs.Content value="exposures" class="space-y-4">
			{#if unscanned}
				<NotScanned
					icon={ScanEyeIcon}
					targetIds={coverage?.uncovered.map((t) => t.target_id) ?? []}
					onLaunched={() => surfaceStore.load(projectId, true)}
				/>
			{:else}
				{#if projectsStore.activeProject}
					<ScopeBar
						projectSlug={projectsStore.activeProject.slug}
						{scope}
						known={[]}
						onChange={setScope}
					/>
				{/if}
				{#key filterKey}
					<ExposuresTable
						{projectId}
						projectWide
						active={activeTab === 'exposures'}
						{initialBand}
						{initialKinds}
						{scope}
					/>
				{/key}
			{/if}
		</Tabs.Content>
		<Tabs.Content value="rules">
			<RulesPanel />
		</Tabs.Content>
		<Tabs.Content value="dismissed">
			<DismissedPanel />
		</Tabs.Content>
	</Tabs.Root>
</div>
