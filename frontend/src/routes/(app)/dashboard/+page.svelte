<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { pageTitle } from '$lib/utilities/page-title';
	import { routeLabels } from '$lib/config/routes';
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import FolderOpen from '@lucide/svelte/icons/folder-open';
	import Plus from '@lucide/svelte/icons/plus';
	import Play from '@lucide/svelte/icons/play';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { Button } from '$lib/components/ui/button';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { dashboardStore } from '$lib/stores/dashboard.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import AddTargetModal from '$lib/components/modals/add-target-modal.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import { setupStage } from '$lib/components/dashboard/first-run/setup';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import FirstRunPanel from '$lib/components/dashboard/first-run/first-run-panel.svelte';
	import Overview from '$lib/components/dashboard/overview/overview.svelte';
	import DashboardSkeleton from '$lib/components/dashboard/dashboard-skeleton.svelte';
	import LoadNotice from '$lib/components/load-notice.svelte';
	import DashboardAsk from '$lib/components/ask/dashboard-ask.svelte';
	import { provideScopeLinks, scopeClause } from '$lib/components/dashboard/scope-links';
	import { scopeFromParams, scopeToParams } from '$lib/utilities/dashboard-scope';
	import { isScoped, type TargetScope } from '$lib/utilities/surface-scope';
	import { auth } from '$lib/stores/auth.svelte';
	import { mayCreateProjects } from '$lib/config/users';
	import { DASHBOARD_SLICE_LABELS } from '$lib/types/dashboard';

	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import { may } from '$lib/utilities/features';
	import { formatDateTime } from '$lib/utilities/dates';
	const LIVE_REFRESH_MS = 30000;

	let activeProject = $derived(projectsStore.activeProject);
	let overview = $derived(dashboardStore.overview);

	let addTargetOpen = $state(false);
	let launchOpen = $state(false);
	let launchTargetIds = $state<string[] | undefined>(undefined);
	let urlScope = $derived(scopeFromParams(page.url.searchParams));
	let scope = $derived(dashboardStore.scope);
	let scoped = $derived(isScoped(scope));
	const live = $derived(
		liveScans.open.filter((run) => run.project_id === activeProject?.id && run.scope === 'full')
	);
	const stage = $derived(
		overview
			? setupStage(overview, scoped, {
					overviewAt: dashboardStore.fetchedAt,
					liveAt: liveScans.fetchedAt,
					statuses: live.map((run) => run.status)
				})
			: 'dashboard'
	);
	const baselineKey = $derived(
		auth.user && activeProject
			? [STORAGE_KEYS.dashboardBaseline, auth.user.id, activeProject.id].join(':')
			: null
	);
	let reviewedKey = $state<string | null>(null);
	$effect(() => {
		const key = baselineKey;
		reviewedKey = null;
		if (!key) return;
		try {
			if (stage === 'empty') localStorage.removeItem(key);
			else if (localStorage.getItem(key) === 'seen') reviewedKey = key;
		} catch {
			/* Session-only progress when storage is unavailable. */
		}
	});
	function openDashboard() {
		reviewedKey = baselineKey;
		if (!baselineKey) return;
		try {
			localStorage.setItem(baselineKey, 'seen');
		} catch {
			/* Session only. */
		}
	}
	const showSetup = $derived(
		stage !== 'dashboard' && (stage !== 'baseline' || reviewedKey !== baselineKey)
	);
	let clause = $derived(
		scoped && overview ? scopeClause(overview.targets.map((t) => t.value)) : ''
	);
	provideScopeLinks({
		get clause() {
			return clause;
		},
		get scope() {
			return scope;
		}
	});
	let notLoaded = $derived(
		dashboardStore.failedSlices.map((slice) => DASHBOARD_SLICE_LABELS[slice])
	);
	let lastProject: string | undefined;
	$effect(() => {
		const pid = activeProject?.id;
		const next = urlScope;
		void dashboardStore.revision;
		untrack(() => {
			if (!pid) return;
			if (lastProject && lastProject !== pid && isScoped(next)) {
				lastProject = pid;
				setScope({});
				return;
			}
			lastProject = pid;
			dashboardStore.init(pid, next);
		});
	});

	function setScope(next: TargetScope) {
		const params = scopeToParams(page.url.searchParams, next);
		const qs = params.toString();
		void goto(qs ? `?${qs}` : page.url.pathname, { keepFocus: true, noScroll: true });
	}

	$effect(() => {
		if (liveScans.completedTick > 0) untrack(() => dashboardStore.refresh());
	});

	$effect(() => {
		if (!liveScans.hasLive && stage === 'dashboard') return;
		const check = () => {
			if (!document.hidden) dashboardStore.refresh();
		};
		const refresh = setInterval(check, LIVE_REFRESH_MS);
		document.addEventListener('visibilitychange', check);
		return () => {
			clearInterval(refresh);
			document.removeEventListener('visibilitychange', check);
		};
	});

	function scanTargets(ids?: string[]) {
		launchTargetIds = ids;
		launchOpen = true;
	}
</script>

<svelte:head><title>{pageTitle(routeLabels.dashboard)}</title></svelte:head>

<div class="surface-dashboard flex flex-col gap-6">
	{#if !activeProject && projectsStore.hasFetched}
		<EmptyState
			icon={FolderOpen}
			title="No project selected"
			description={mayCreateProjects(auth.user)
				? 'Select or create a project.'
				: 'Select a project.'}
		/>
	{:else if dashboardStore.error && !overview}
		<EmptyState
			icon={TriangleAlert}
			title="Dashboard not loaded"
			description={dashboardStore.error}
		>
			<Button
				variant="outline"
				size="sm"
				onclick={() => dashboardStore.refresh()}
				disabled={dashboardStore.loading}
			>
				Retry
			</Button>
		</EmptyState>
	{:else if showSetup && stage !== 'dashboard' && overview && activeProject}
		{#key activeProject.id}
			<FirstRunPanel
				{overview}
				{stage}
				{live}
				projectName={activeProject.name}
				onAdd={() => (addTargetOpen = true)}
				onDashboard={openDashboard}
			/>
		{/key}
	{:else if overview}
		{#if notLoaded.length}
			<LoadNotice
				sections={notLoaded}
				busy={dashboardStore.loading}
				onRetry={() => dashboardStore.refresh()}
			/>
		{/if}

		{#if activeProject}
			<Overview
				{overview}
				projectId={activeProject.id}
				projectSlug={activeProject.slug}
				baseline={overview.runs_completed > 0 &&
					overview.runs_completed === overview.targets_assessed}
				onScope={setScope}
			/>
			<footer class="dashboardFooter">
				<span>Updated {formatDateTime(overview.generated_at)}</span>
				<div class="dashboardTools">
					<DashboardAsk {scope} />
					{#if may(Feature.TARGETS) || may(Feature.SCANS)}
						<DropdownMenu.Root>
							<DropdownMenu.Trigger aria-label="Dashboard actions"
								><Ellipsis class="size-4" /></DropdownMenu.Trigger
							>
							<DropdownMenu.Content align="end">
								{#if may(Feature.TARGETS)}
									<DropdownMenu.Item onclick={() => (addTargetOpen = true)}
										><Plus class="size-4" />Add target</DropdownMenu.Item
									>
								{/if}
								{#if may(Feature.SCANS)}
									<DropdownMenu.Item
										disabled={!overview.targets_total}
										onclick={() =>
											scanTargets(scoped ? overview?.targets.map((t) => t.id) : undefined)}
										><Play class="size-4" />Start scan</DropdownMenu.Item
									>
								{/if}
							</DropdownMenu.Content>
						</DropdownMenu.Root>
					{/if}
				</div>
			</footer>
		{/if}
	{:else}
		<DashboardSkeleton />
	{/if}
</div>

<AddTargetModal bind:open={addTargetOpen} />
<LaunchDialog bind:open={launchOpen} targetIds={launchTargetIds} />
