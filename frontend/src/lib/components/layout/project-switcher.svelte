<script lang="ts">
	import { Skeleton } from '$lib/components/ui/skeleton';
	import * as Popover from '$lib/components/ui/popover';
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/utilities/strings';
	import ProjectPicker from './project-picker.svelte';
	import ManageProjects from './manage-projects.svelte';
	import { rememberProject } from './project-groups';
	import * as Sidebar from '$lib/components/ui/sidebar/index.js';

	import ChevronsUpDownIcon from '@lucide/svelte/icons/chevrons-up-down';
	import PlusIcon from '@lucide/svelte/icons/plus';
	import Settings from '@lucide/svelte/icons/settings-2';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import FolderLock from '@lucide/svelte/icons/folder-lock';
	import { auth } from '$lib/stores/auth.svelte';
	import { mayCreateProjects, NO_PROJECT_ACCESS } from '$lib/config/users';
	import type { Project } from '$lib/types/project';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { coerceInstanceMode, MODE_LABELS } from '$lib/config/capabilities';
	import AddProjectModal from '$lib/components/modals/add-project-modal.svelte';
	import ProjectIcon from '../project-icons.svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { projectSwitchRedirect } from '$lib/config/routes';

	const sidebar = Sidebar.useSidebar();

	const activeProject = $derived(projectsStore.activeProject);
	let isLoading = $derived(projectsStore.isLoading);
	let loadFailed = $derived(!!projectsStore.loadError && !projectsStore.hasFetched);
	let modeLabel = $derived(MODE_LABELS[coerceInstanceMode(capabilitiesStore.mode)]);

	let canCreate = $derived(mayCreateProjects(auth.user));

	let showAddModal = $state(false);
	let showManage = $state(false);
	let open = $state(false);
	let picker = $state<ReturnType<typeof ProjectPicker>>();
	let recent = $state<string[]>([]);
	const count = $derived(activeProject ? plural(activeProject.target_count, 'target') : '');
	$effect(() => {
		const user = auth.user?.id;
		const id = activeProject?.id;
		recent = user && id ? rememberProject(user, id) : [];
	});
	function toggle(next: boolean) {
		open = next;
		if (next) void projectsStore.reconcile();
	}

	function handleProjectSelect(project: Project) {
		open = false;
		if (sidebar.isMobile) sidebar.setOpenMobile(false);
		if (project.id === activeProject?.id) return;
		const redirect = projectSwitchRedirect(page.url.pathname, project.slug);
		if (redirect) void goto(redirect);
		else projectsStore.setActiveProject(project);
	}
</script>

<AddProjectModal bind:open={showAddModal} />

{#if auth.user?.is_superuser}<ManageProjects bind:open={showManage} />{/if}

<Sidebar.Menu>
	<Sidebar.MenuItem>
		{#if isLoading}
			<Sidebar.MenuButton size="lg" disabled aria-busy="true">
				<Skeleton class="aspect-square size-8 shrink-0 rounded-lg" />
				<div class="grid flex-1 gap-1.5 text-start">
					<Skeleton class="h-3.5 w-24" />
					<Skeleton class="h-3 w-16" />
				</div>
			</Sidebar.MenuButton>
		{:else if loadFailed && !activeProject}
			<Sidebar.MenuButton
				size="lg"
				tooltipContent="Projects not loaded · Retry"
				onclick={() => projectsStore.fetchProjects()}
			>
				<div
					class="flex aspect-square size-8 items-center justify-center rounded-lg border border-dashed"
				>
					<TriangleAlert class="size-4 text-warning" />
				</div>
				<div class="grid flex-1 text-start text-sm leading-tight">
					<span class="truncate font-medium">Projects not loaded</span>
					<span class="truncate text-xs text-muted-foreground">Retry</span>
				</div>
			</Sidebar.MenuButton>
		{:else if !activeProject && !canCreate}
			<Sidebar.MenuButton size="lg" aria-disabled="true" tooltipContent={NO_PROJECT_ACCESS.title}>
				<div
					class="flex aspect-square size-8 items-center justify-center rounded-lg border border-dashed"
				>
					<FolderLock class="size-4 text-muted-foreground" />
				</div>
				<div class="grid flex-1 text-start text-sm leading-tight">
					<span class="truncate font-medium">{NO_PROJECT_ACCESS.title}</span>
				</div>
			</Sidebar.MenuButton>
		{:else if !activeProject}
			<Sidebar.MenuButton size="lg" onclick={() => (showAddModal = true)}>
				<div
					class="flex aspect-square size-8 items-center justify-center rounded-lg border border-dashed"
				>
					<PlusIcon class="size-4" />
				</div>
				<div class="grid flex-1 text-start text-sm leading-tight">
					<span class="truncate font-medium">Create project</span>
					<span class="truncate text-xs text-muted-foreground">No projects</span>
				</div>
			</Sidebar.MenuButton>
		{:else}
			<Popover.Root {open} onOpenChange={toggle}>
				<Popover.Trigger>
					{#snippet child({ props })}
						<Sidebar.MenuButton
							{...props}
							size="lg"
							aria-label={'Switch project, ' + activeProject.name + ', ' + count}
							title={activeProject.name + ' · ' + count}
							class="gap-[9px] data-[state=open]:bg-accent"
						>
							<div
								class="bg-primary/12 text-primary grid size-[30px] shrink-0 place-items-center rounded-lg group-data-[collapsible=icon]:size-8"
							>
								<ProjectIcon project={activeProject} class="size-4 text-primary" />
							</div>
							<div
								class="grid min-w-0 flex-1 gap-0.5 text-start leading-[1.2] group-data-[collapsible=icon]:hidden"
							>
								<span class="truncate text-sm font-semibold tracking-[-0.01em]"
									>{activeProject.name}</span
								>
								<span class="truncate text-xs font-normal text-muted-foreground">{count}</span>
							</div>
							<ChevronsUpDownIcon
								class="ms-auto size-4 text-muted-foreground group-data-[collapsible=icon]:hidden"
							/>
						</Sidebar.MenuButton>
					{/snippet}
				</Popover.Trigger>
				<Popover.Content
					align="start"
					side={sidebar.isMobile ? 'bottom' : 'right'}
					sideOffset={6}
					collisionPadding={10}
					onOpenAutoFocus={(event) => {
						event.preventDefault();
						picker?.focus();
					}}
					aria-label="Switch project"
					class="flex max-h-(--bits-popover-content-available-height) w-[min(302px,calc(100vw-20px))] flex-col overflow-hidden rounded-xl p-0 shadow-lg"
				>
					<ProjectPicker bind:this={picker} {recent} onselect={handleProjectSelect} />
					<div class="shrink-0 border-t p-1">
						{#if canCreate}
							<Button
								size="sm"
								variant="ghost"
								class="w-full justify-start gap-2.5 text-sm max-md:h-11"
								onclick={() => {
									open = false;
									showAddModal = true;
								}}
							>
								<PlusIcon />Create project</Button
							>
						{/if}
						{#if auth.user?.is_superuser}
							<Button
								size="sm"
								variant="ghost"
								class="w-full justify-start gap-2.5 text-sm max-md:h-11"
								onclick={() => {
									open = false;
									showManage = true;
								}}
							>
								<Settings />Manage projects</Button
							>
						{/if}
						<div class="flex justify-between px-3 py-2 text-xs text-muted-foreground">
							<span>Instance mode</span><span>{modeLabel}</span>
						</div>
					</div>
				</Popover.Content>
			</Popover.Root>
		{/if}
	</Sidebar.MenuItem>
</Sidebar.Menu>
