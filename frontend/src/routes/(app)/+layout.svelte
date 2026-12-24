<script lang="ts">
	import '$lib/components/layout/workspace.css';
	import { afterNavigate, beforeNavigate, goto, onNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { auth } from '$lib/stores/auth.svelte';
	import { onboardingStore } from '$lib/stores/onboarding.svelte';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { notificationStore } from '$lib/stores/notifications.svelte';
	import { sseStore } from '$lib/stores/sse.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { onMount, untrack } from 'svelte';
	import { providePalette } from '$lib/components/layout/palette/context.svelte';
	import AppSidebar from '$lib/components/layout/app-sidebar.svelte';
	import TopBar from '$lib/components/layout/top-bar.svelte';
	import NotificationToasts from '$lib/components/notifications/notification-toasts.svelte';
	import * as Sidebar from '$lib/components/ui/sidebar/index.js';
	import { SIDEBAR_COOKIE_NAME } from '$lib/components/ui/sidebar/constants.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { Spinner } from '$lib/components/ui/spinner/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import ServerOff from '@lucide/svelte/icons/server-off';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import FolderLock from '@lucide/svelte/icons/folder-lock';
	import PlusIcon from '@lucide/svelte/icons/plus';
	import AddProjectModal from '$lib/components/modals/add-project-modal.svelte';
	import CreateFirstProjectModal from '$lib/components/modals/create-first-project-modal.svelte';
	import ProxySendConfirm from '$lib/components/scans/results/endpoints/proxy-send-confirm.svelte';
	import UpdateDialog from '$lib/components/updates/update-dialog.svelte';
	import {
		crumbHref,
		getRouteLabel,
		needsProject,
		PROJECT_PARAM,
		ROUTES,
		UUID_REGEX
	} from '$lib/config/routes';
	import { TARGET_INVENTORY_CHANGED } from '$lib/api/targets';
	import { FEATURE_REFUSED_EVENT, PROJECT_LOST_EVENT } from '$lib/api/client';
	import { mayCreateProjects, NO_PROJECT_ACCESS } from '$lib/config/users';
	import { breadcrumbStore } from '$lib/stores/breadcrumbs.svelte';
	import { previousPage } from '$lib/stores/previous-page.svelte';
	import ActivityPanel from '$lib/components/activity/activity-panel.svelte';
	import { navTrail, useSidebarNav } from '$lib/components/layout/sidebar-nav.svelte';

	let { children } = $props();
	providePalette();

	let sidebarOpen = $state(true);
	let addingProject = $state(false);

	onMount(() => {
		const reconcile = () => void projectsStore.reconcile();
		window.addEventListener(PROJECT_LOST_EVENT, reconcile);
		// Batch the individual completion events from a bulk delete.
		let timer: ReturnType<typeof setTimeout>;
		const refreshCounts = () => {
			clearTimeout(timer);
			timer = setTimeout(() => void projectsStore.reconcile({ force: true }), 250);
		};
		window.addEventListener(TARGET_INVENTORY_CHANGED, refreshCounts);
		window.addEventListener('focus', reconcile);
		return () => {
			clearTimeout(timer);
			window.removeEventListener(PROJECT_LOST_EVENT, reconcile);
			window.removeEventListener(TARGET_INVENTORY_CHANGED, refreshCounts);
			window.removeEventListener('focus', reconcile);
		};
	});

	onMount(() => {
		const reload = (e: Event) => auth.featureRefused(String((e as CustomEvent).detail ?? ''));
		window.addEventListener(FEATURE_REFUSED_EVENT, reload);
		return () => window.removeEventListener(FEATURE_REFUSED_EVENT, reload);
	});

	onMount(() => {
		const saved = document.cookie
			.split('; ')
			.find((c) => c.startsWith(`${SIDEBAR_COOKIE_NAME}=`))
			?.split('=')[1];
		if (saved !== undefined) {
			sidebarOpen = saved === 'true';
		}
	});

	$effect(() => {
		if (!auth.isLoading && !auth.isAuthenticated && !auth.unreachable) {
			goto(ROUTES.loginThen(page.url.pathname + page.url.search));
		}
	});

	$effect(() => {
		if (auth.isAuthenticated) {
			untrack(() => projectsStore.fetchProjects());
		}
	});

	function projectNamedBy(url: URL | undefined) {
		const slug = url?.searchParams.get(PROJECT_PARAM);
		if (!slug || slug === projectsStore.activeProject?.slug) return null;
		return projectsStore.projects.find((p) => p.slug === slug) ?? null;
	}

	function settleProjectParam() {
		if (!page.url.searchParams.has(PROJECT_PARAM)) return;
		if (!projectsStore.hasFetched && !projectsStore.error) return;
		const project = projectNamedBy(page.url);
		if (project) projectsStore.setActiveProject(project);
		const url = new URL(location.href);
		url.searchParams.delete(PROJECT_PARAM);
		void goto(url, { replaceState: true, keepFocus: true, noScroll: true });
	}

	onNavigate((navigation) => {
		const project = projectNamedBy(navigation.to?.url);
		if (project) projectsStore.setActiveProject(project);
	});

	afterNavigate(() => settleProjectParam());

	$effect(() => {
		if (projectsStore.hasFetched || projectsStore.error) untrack(settleProjectParam);
	});

	$effect(() => {
		if (auth.isAuthenticated && !auth.isLoading && !capabilitiesStore.hasFetched) {
			capabilitiesStore.fetch();
		}
	});

	$effect(() => {
		if (auth.isAuthenticated && !auth.isLoading) {
			if (!onboardingStore.hasFetched) {
				untrack(() => onboardingStore.fetchStatus());
				return;
			}
			const status = onboardingStore.status;
			if (
				status &&
				!status.completed &&
				status.can_setup &&
				page.url.pathname !== ROUTES.onboarding
			) {
				goto(ROUTES.onboarding);
			}
		}
	});

	$effect(() => {
		const projectId = projectsStore.activeProject?.id;
		if (!auth.isAuthenticated || auth.isLoading || !projectId) return;
		untrack(() => {
			if (notificationStore.isLoading && notificationStore.projectId === projectId) return;
			if (notificationStore.hasLoaded && notificationStore.projectId === projectId) return;
			notificationStore.loadNotifications(projectId);
		});
	});

	$effect(() => {
		if (auth.isAuthenticated && !auth.isLoading) {
			const projectId = projectsStore.activeProject?.id;
			sseStore.init(projectId);
			notificationStore.subscribeSSE(projectId);

			return () => {
				notificationStore.unsubscribeSSE();
				sseStore.destroy();
			};
		}
	});

	$effect(() => {
		const projectId = projectsStore.activeProject?.id;
		if (auth.isAuthenticated && !auth.isLoading && projectId) liveScans.init(projectId);
	});

	let projectsFailed = $derived(
		!!projectsStore.loadError && !projectsStore.hasFetched && projectsStore.projects.length === 0
	);

	let noProjects = $derived(
		auth.isAuthenticated &&
			!auth.isLoading &&
			!projectsStore.isLoading &&
			projectsStore.hasFetched &&
			projectsStore.projects.length === 0
	);

	let isAdmin = $derived(auth.user?.is_superuser ?? false);

	let showRequiredProjectCreateModal = $derived(
		noProjects && isAdmin && onboardingStore.status?.completed === true
	);

	let noProjectAccess = $derived(noProjects && !isAdmin && needsProject(page.url.pathname));

	const NEW_ENTITY_LABEL: Record<string, string> = {
		contexts: 'New context',
		engines: 'New engine'
	};

	const sidebarNav = useSidebarNav();

	type Crumb = { label: string; href: string; pending?: boolean };

	const CRUMB_WAIT_MS = 2500;
	let crumbWaiting = $state(true);
	$effect(() => {
		void page.url.pathname;
		crumbWaiting = true;
		const timer = setTimeout(() => (crumbWaiting = false), CRUMB_WAIT_MS);
		return () => clearTimeout(timer);
	});

	let breadcrumbs = $derived.by((): Crumb[] => {
		const path = page.url.pathname;
		const segments = path.split('/').filter(Boolean);

		const segmentCrumbs = (segment: string, index: number): Crumb | Crumb[] | null => {
			const href = crumbHref('/' + segments.slice(0, index + 1).join('/'));
			const trail = breadcrumbStore.getTrail(segment);
			if (trail) return trail;
			const override = breadcrumbStore.getLabel(segment);
			if (override) return { label: override, href };

			if (segment === 'new') {
				const parent = segments[index - 1];
				return { label: NEW_ENTITY_LABEL[parent] ?? 'New', href };
			}

			if (UUID_REGEX.test(segment)) {
				return { label: segment.slice(0, 8), href, pending: crumbWaiting };
			}

			const label = getRouteLabel(segment);
			if (!label) return null;
			return { label, href };
		};

		const nav = navTrail(sidebarNav.all, path);
		const from = nav ? nav.depth - (nav.sibling ? 1 : 0) : 0;
		const crumbs = [
			...(nav?.crumbs ?? []),
			...segments
				.slice(from)
				.flatMap((segment, i) => segmentCrumbs(segment, from + i))
				.filter((crumb): crumb is Crumb => crumb !== null)
		];
		return crumbs.filter((crumb, i) => i === 0 || crumb.label !== crumbs[i - 1].label);
	});

	// back links
	beforeNavigate(({ from, to, type }) => {
		if (!from || !to || type === 'popstate' || from.url.pathname === to.url.pathname) return;
		if (previousPage.returns(from.url.pathname, to.url.pathname + to.url.search)) return;
		const here = breadcrumbs.at(-1);
		if (!here || here.pending) return;
		previousPage.record(to.url.pathname, {
			label: here.label,
			href: from.url.pathname + from.url.search
		});
	});
</script>

<NotificationToasts />
<CreateFirstProjectModal open={showRequiredProjectCreateModal} />
<AddProjectModal bind:open={addingProject} />
<ProxySendConfirm />
<UpdateDialog />

{#if auth.isLoading}
	<div class="min-h-screen flex flex-col items-center justify-center gap-3">
		<Spinner />
		<p class="text-muted-foreground">Loading…</p>
	</div>
{:else if auth.unreachable}
	<div class="flex min-h-screen items-center justify-center p-6">
		<EmptyState
			icon={ServerOff}
			title="Server not reachable"
			description={auth.unreachable}
			class="w-full max-w-lg"
		>
			<Button size="sm" variant="outline" onclick={() => auth.checkAuth([])}>Retry</Button>
		</EmptyState>
	</div>
{:else if auth.isAuthenticated}
	<Sidebar.Provider open={sidebarOpen} class="!h-svh !min-h-0 overflow-hidden">
		<a
			href="#content"
			class="sr-only rounded-md bg-background text-sm font-medium shadow-md ring-2 ring-ring focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-60 focus:px-3 focus:py-2"
			onclick={(e) => {
				e.preventDefault();
				document.getElementById('content')?.focus();
			}}
		>
			Skip to content
		</a>
		<AppSidebar variant="inset" />
		<Sidebar.Inset class="min-w-0">
			<div class="flex flex-1 flex-col min-h-0 overflow-hidden">
				<div
					class="relative flex flex-1 flex-col rounded-lg bg-background shadow-sm overflow-hidden"
				>
					<TopBar breadcrumbs={[{ label: 'Workspace' }, ...breadcrumbs]} />
					<div class="relative flex flex-1 min-h-0 overflow-hidden">
						<ScrollArea class="min-h-0 min-w-0 flex-1">
							<div
								id="content"
								tabindex="-1"
								class="p-6 outline-none has-[[data-selection-bar]]:pb-48 sm:has-[[data-selection-bar]]:pb-32"
							>
								{#if projectsFailed}
									<EmptyState
										icon={TriangleAlert}
										title="Projects not loaded"
										description={projectsStore.loadError ?? undefined}
									>
										<Button
											size="sm"
											variant="outline"
											disabled={projectsStore.isLoading}
											onclick={() => projectsStore.fetchProjects()}
										>
											Retry
										</Button>
									</EmptyState>
								{:else if noProjectAccess}
									<EmptyState
										icon={FolderLock}
										title={NO_PROJECT_ACCESS.title}
										description={NO_PROJECT_ACCESS.description}
									>
										{#if mayCreateProjects(auth.user)}
											<Button size="sm" onclick={() => (addingProject = true)}>
												<PlusIcon class="size-4" />
												Create project
											</Button>
										{/if}
									</EmptyState>
								{:else}
									{@render children()}
								{/if}
							</div>
						</ScrollArea>
						<ActivityPanel />
					</div>
				</div>
			</div>
		</Sidebar.Inset>
	</Sidebar.Provider>
{/if}

<style>
	:global([data-variant='inset'][data-state='collapsed'] [data-slot='sidebar-gap']) {
		width: var(--sidebar-width-icon) !important;
	}
	:global([data-variant='inset'][data-state='collapsed'] [data-slot='sidebar-container']) {
		width: var(--sidebar-width-icon) !important;
		overflow: visible !important;
		padding: 0 !important;
	}
</style>
