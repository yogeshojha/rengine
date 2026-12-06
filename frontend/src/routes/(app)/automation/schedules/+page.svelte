<script lang="ts">
	import RefreshButton from '$lib/components/refresh-button.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { plural } from '$lib/utilities/strings';
	import { pageTitle } from '$lib/utilities/page-title';
	import { routeLabels } from '$lib/config/routes';
	import { untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import Plus from '@lucide/svelte/icons/plus';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';

	import { scanSchedulesStore } from '$lib/stores/scan-schedules.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { instanceSettingsStore } from '$lib/stores/instanceSettings.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import EmptyState from '$lib/components/empty-state.svelte';
	import PageHeader from '$lib/components/page-header.svelte';
	import RowSkeleton from '$lib/components/skeleton/row-skeleton.svelte';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import {
		fitColumns,
		selectAllState,
		trackWidth
	} from '$lib/components/scans/results/table/columns';
	import ScheduleRow from '$lib/components/schedules/schedule-row.svelte';
	import { SCHEDULE_COLUMNS, SCHEDULE_LEAD_COLUMNS } from '$lib/components/schedules/columns';
	import ScheduleModal from '$lib/components/schedules/schedule-modal.svelte';
	import SelectionDeleteBar from '$lib/components/selection-delete-bar.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import { scanSchedulesApi } from '$lib/api/scan-schedules';
	import { SvelteSet } from 'svelte/reactivity';
	import type { ScanScheduleRead } from '$lib/types/scan-schedule';

	const picked = new SvelteSet<string>();
	const setup = $derived(may(Feature.SCAN_SETUP));

	let tableWidth = $state(0);
	const columns = $derived(fitColumns(SCHEDULE_COLUMNS, tableWidth, SCHEDULE_LEAD_COLUMNS, setup));
	const selectAll = $derived(selectAllState(picked.size, scanSchedulesStore.schedules.length));

	function toggleCheck(id: string) {
		if (picked.has(id)) picked.delete(id);
		else picked.add(id);
	}

	function toggleAll() {
		const all = picked.size >= scanSchedulesStore.schedules.length;
		picked.clear();
		if (!all) for (const schedule of scanSchedulesStore.schedules) picked.add(schedule.id);
	}

	let isRefreshing = $state(false);
	let showModal = $state(false);
	let editing = $state<ScanScheduleRead | null>(null);
	let scheduleToDelete = $state<ScanScheduleRead | null>(null);
	let showDeleteDialog = $state(false);
	let isDeleting = $state(false);
	let loaded = $derived(
		projectsStore.activeProject
			? scanSchedulesStore.fetchedProjectId === projectsStore.activeProject.id
			: projectsStore.hasFetched
	);
	const empty = $derived(loaded && scanSchedulesStore.schedules.length === 0);

	$effect(() => {
		const project = projectsStore.activeProject;
		const hasFetched = projectsStore.hasFetched;
		if (project && hasFetched) {
			untrack(() => {
				if (scanSchedulesStore.fetchedProjectId !== project.id) {
					picked.clear();
					scanSchedulesStore.fetchSchedules(project.id);
				}
				if (!instanceSettingsStore.hasFetched) {
					instanceSettingsStore.fetch();
				}
			});
		}
	});

	function handleNew() {
		if (!projectsStore.activeProject) {
			toast.error('No project selected');
			return;
		}
		editing = null;
		showModal = true;
	}

	function handleEdit(schedule: ScanScheduleRead) {
		editing = schedule;
		showModal = true;
	}

	async function handleRunNow(schedule: ScanScheduleRead) {
		const project = projectsStore.activeProject;
		if (!project) return;
		const count = await scanSchedulesStore.runNow(schedule.id, project.id);
		if (count !== null) {
			toast.success(`${plural(count, 'scan')} started`);
		} else {
			toast.error(scanSchedulesStore.error ?? 'Schedule not started');
		}
	}

	async function handleTogglePause(schedule: ScanScheduleRead) {
		const project = projectsStore.activeProject;
		if (!project) return;
		const paused = schedule.status !== 'paused';
		const updated = await scanSchedulesStore.setPaused(schedule.id, project.id, paused);
		if (updated) {
			toast.success(paused ? 'Schedule paused' : 'Schedule resumed');
		} else {
			toast.error(scanSchedulesStore.error ?? 'Schedule not updated');
		}
	}

	function handleDeleteRequest(schedule: ScanScheduleRead) {
		scheduleToDelete = schedule;
		showDeleteDialog = true;
	}

	async function confirmDelete() {
		const project = projectsStore.activeProject;
		if (!scheduleToDelete || !project) return;
		isDeleting = true;
		try {
			const ok = await scanSchedulesStore.deleteSchedule(scheduleToDelete.id, project.id);
			if (ok) {
				toast.success('Schedule deleted');
				picked.delete(scheduleToDelete.id);
				showDeleteDialog = false;
				scheduleToDelete = null;
			} else {
				toast.error(scanSchedulesStore.error ?? 'Schedule not deleted');
			}
		} finally {
			isDeleting = false;
		}
	}

	async function handleRefresh() {
		const project = projectsStore.activeProject;
		if (!project) return;
		isRefreshing = true;
		try {
			await scanSchedulesStore.fetchSchedules(project.id);
			if (scanSchedulesStore.error) toast.error(scanSchedulesStore.error);
		} finally {
			isRefreshing = false;
		}
	}
</script>

<svelte:head><title>{pageTitle(routeLabels.schedules)}</title></svelte:head>

<div class="flex flex-col gap-6">
	<PageHeader title={routeLabels.schedules}>
		{#snippet actions()}
			<RefreshButton onclick={handleRefresh} busy={isRefreshing} />
			{#if !empty}
				<GrantedControl feature={Feature.SCAN_SETUP}>
					{#snippet children({ denied, props })}
						<Button {...props} size="sm" disabled={denied} onclick={handleNew}>
							<Plus class="size-4" />
							New schedule
						</Button>
					{/snippet}
				</GrantedControl>
			{/if}
		{/snippet}
	</PageHeader>

	{#if !loaded && scanSchedulesStore.error && !scanSchedulesStore.isLoading}
		<EmptyState
			icon={TriangleAlert}
			title="Schedules not loaded"
			description={scanSchedulesStore.error}
		>
			<Button size="sm" variant="outline" onclick={handleRefresh} disabled={isRefreshing}>
				Retry
			</Button>
		</EmptyState>
	{:else if !loaded}
		<Card.Root class="gap-0 overflow-hidden py-0">
			<RowSkeleton rows={4} avatar={null} trailing="h-5 w-20 rounded-md" />
		</Card.Root>
	{:else if empty}
		<EmptyState
			icon={CalendarClock}
			title="No schedules"
			description="One-off, hourly, daily or cron."
		>
			<GrantedControl feature={Feature.SCAN_SETUP}>
				{#snippet children({ denied, props })}
					<Button {...props} size="sm" disabled={denied} onclick={handleNew}>
						<Plus class="size-4" />
						New schedule
					</Button>
				{/snippet}
			</GrantedControl>
		</EmptyState>
	{:else}
		<Card.Root class="gap-0 overflow-hidden py-0" {@attach trackWidth((w) => (tableWidth = w))}>
			<ScrollArea orientation="horizontal">
				<div role="table" aria-label="Schedules">
					<ListHeader
						lead={SCHEDULE_LEAD_COLUMNS}
						{columns}
						selectAllChecked={selectAll}
						selectAllLabel="Select every schedule"
						onSelectAll={setup ? toggleAll : undefined}
						sortKey=""
						sortDir={1}
						onSort={() => {}}
					/>
					{#each scanSchedulesStore.schedules as schedule (schedule.id)}
						<ScheduleRow
							{schedule}
							{columns}
							selectable={setup}
							checked={picked.has(schedule.id)}
							onCheck={() => toggleCheck(schedule.id)}
							onEdit={() => handleEdit(schedule)}
							onRunNow={() => handleRunNow(schedule)}
							onTogglePause={() => handleTogglePause(schedule)}
							onDelete={() => handleDeleteRequest(schedule)}
						/>
					{/each}
				</div>
			</ScrollArea>
		</Card.Root>
	{/if}
</div>

<ScheduleModal bind:open={showModal} schedule={editing} onClose={() => (editing = null)} />

{#if scheduleToDelete}
	<ConfirmDialog
		destructive
		confirmLabel="Delete"
		loadingLabel="Deleting"
		bind:open={showDeleteDialog}
		title="Delete schedule"
		description={`Schedule ${scheduleToDelete.name} is removed.`}
		loading={isDeleting}
		onOpenChange={(open) => {
			showDeleteDialog = open;
			if (!open) scheduleToDelete = null;
		}}
		onConfirm={confirmDelete}
	/>
{/if}

{#if setup}
	<SelectionDeleteBar
		ids={[...picked]}
		noun="schedule"
		remove={(id) => scanSchedulesApi.remove(id, projectsStore.activeProject?.id ?? '')}
		onDone={() => {
			picked.clear();
			const project = projectsStore.activeProject;
			if (project) void scanSchedulesStore.fetchSchedules(project.id);
		}}
		onClear={() => picked.clear()}
	/>
{/if}
