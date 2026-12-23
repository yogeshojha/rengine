<script lang="ts">
	import NavMain from './nav-main.svelte';
	import NavUser from './nav-user.svelte';
	import UpdateRow from './update-row.svelte';
	import ProjectSwitcher from './project-switcher.svelte';
	import * as Sidebar from '$lib/components/ui/sidebar/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { untrack, type ComponentProps } from 'svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { whatsNewStore } from '$lib/stores/whats-new.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
	import { sidebarLayout } from '$lib/stores/sidebar-layout.svelte';
	import { updates } from '$lib/stores/updates.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { useSidebarNav } from './sidebar-nav.svelte';
	import { useSidebar } from '$lib/components/ui/sidebar/index.js';
	import { page } from '$app/state';
	import { PRODUCT_NAME } from '$lib/constants';
	import { ROUTES } from '$lib/config/routes';

	let {
		ref = $bindable(null),
		collapsible = 'icon',
		...restProps
	}: ComponentProps<typeof Sidebar.Root> = $props();

	const nav = useSidebarNav();
	const sidebar = useSidebar();
	const pathname = $derived(page.url.pathname);

	$effect(() => {
		void pathname;
		untrack(() => sidebar.setOpenMobile(false));
	});

	$effect(() => {
		const id = projectsStore.activeProject?.id;
		const finished = liveScans.completedTick > 0;
		if (id) untrack(() => void whatsNewStore.fetch(id, finished));
	});

	$effect(() => {
		if (nav.bountyOn && may(Feature.BOUNTY_HUB)) untrack(() => void bountyVocabulary.load());
	});

	$effect(() => {
		void auth.user?.id;
		untrack(() => sidebarLayout.load());
	});

	$effect(() => {
		void pathname;
		if (auth.user?.is_superuser) untrack(() => void updates.fetch());
	});

	const userData = $derived({
		name: auth.user?.username ?? '',
		email: auth.user?.email ?? '',
		is_superuser: auth.user?.is_superuser ?? false
	});
</script>

<Sidebar.Root bind:ref {collapsible} variant="inset" {...restProps}>
	<Sidebar.Header>
		{#if pathname === ROUTES.dashboard}
			<div class="dashboard-brand hidden"><span aria-hidden="true">r</span>{PRODUCT_NAME}</div>
		{/if}
		<ProjectSwitcher />
	</Sidebar.Header>
	<Sidebar.Content class="overflow-hidden">
		<ScrollArea class="min-h-0 flex-1">
			<NavMain groups={nav.main} />
		</ScrollArea>
	</Sidebar.Content>
	<Sidebar.Footer class="border-t border-sidebar-border">
		<NavMain groups={nav.footer} class="p-0" />
		<UpdateRow />
		<NavUser user={userData} />
	</Sidebar.Footer>
	<Sidebar.Rail />
</Sidebar.Root>
