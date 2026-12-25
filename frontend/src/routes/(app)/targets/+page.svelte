<script lang="ts">
	import PageHeader from '$lib/components/page-header.svelte';
	import { Feature } from '$lib/config/features';
	import { may, mayAny } from '$lib/utilities/features';
	import { plural } from '$lib/utilities/strings';
	import { pageTitle } from '$lib/utilities/page-title';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { targetsStore } from '$lib/stores/targets.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { sseStore } from '$lib/stores/sse.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { SSEChannel, SSEEventType } from '$lib/types/sse';
	import type { ActivityLog } from '$lib/types/activity';
	import { targetsApi } from '$lib/api/targets';
	import type { Target } from '$lib/types/target';
	import * as Card from '$lib/components/ui/card';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { Button } from '$lib/components/ui/button';
	import Upload from '@lucide/svelte/icons/upload';
	import Play from '@lucide/svelte/icons/play';
	import Plus from '@lucide/svelte/icons/plus';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { toast } from 'svelte-sonner';

	import TargetFilters from '$lib/components/targets/target-filters.svelte';
	import ProjectEstateTray from '$lib/components/targets/project-estate-tray.svelte';
	import TargetViewControls from '$lib/components/targets/target-view-controls.svelte';
	import TargetsSkeleton from '$lib/components/targets/list/targets-skeleton.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import FilterChips from '$lib/components/scans/results/table/filter-chips.svelte';
	import Hint from '$lib/components/hint.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import CompareSheet from '$lib/components/scans/history/compare-sheet.svelte';
	import TargetsStrip from '$lib/components/targets/list/targets-strip.svelte';
	import TargetRow from '$lib/components/targets/list/target-row.svelte';
	import { RowCursor } from '$lib/components/scans/results/table/row-cursor.svelte';
	import ShortcutsDialog, { type Shortcut } from '$lib/components/shortcuts-dialog.svelte';
	import { TargetRuns } from '$lib/components/targets/list/target-runs.svelte';
	import { FOLDED_INTO_TARGET, TARGET_SELECTION, TCOL } from '$lib/components/targets/list/columns';
	import {
		TARGET_COLUMNS,
		TARGET_COLUMN_LABELS,
		targetPrefs
	} from '$lib/components/targets/list/prefs.svelte';
	import { asDensity } from '$lib/components/scans/results/table/columns';
	import { TARGET_TYPE_ICONS_COMPACT } from '$lib/config/icons';
	import {
		ENRICHMENT_LABELS,
		TargetType,
		formatTargetTypePlural,
		type EnrichmentKind
	} from '$lib/types/target';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import Columns3 from '@lucide/svelte/icons/columns-3';
	import Keyboard from '@lucide/svelte/icons/keyboard';
	import { forgetFindings } from '$lib/components/scans/history/findings';
	import TargetEmptyState from '$lib/components/targets/target-empty-state.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import AddTargetModal from '$lib/components/modals/add-target-modal.svelte';
	import ResultsPagination from '$lib/components/scans/results/table/results-pagination.svelte';
	import ScanHistoryModal from '$lib/components/targets/scan-history-modal.svelte';
	import BulkActionBar from '$lib/components/targets/bulk-action-bar.svelte';
	import ImportTargetsModal from '$lib/components/modals/import-targets-modal.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import ScheduleModal from '$lib/components/schedules/schedule-modal.svelte';
	import WhoisDetailDialog from '$lib/components/whois/whois-detail-dialog.svelte';
	import BgpDetailDialog from '$lib/components/bgp-ripestat-modal/bgp-detail-dialog.svelte';
	import DnsDetailDialog from '$lib/components/dns-modal/dns-detail-dialog.svelte';
	import { downloadTargets, type ExportFormat } from '$lib/utilities/target-export';
	import {
		SIGNAL_LABELS,
		type SignalFilter,
		type SortDir,
		type SortKey
	} from '$lib/utilities/target-signals';
	import { TaskStatus } from '$lib/types/task-status';
	import { browser } from '$app/environment';
	import { goto, replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import TargetViewsMenu from '$lib/components/targets/target-views-menu.svelte';
	import { ROUTES, routeLabels, UUID_REGEX } from '$lib/config/routes';

	let urlReady = $state(false);

	function parseQuery(params: URLSearchParams, whole = false) {
		const n = (v: string | null) => {
			const parsed = parseInt(v ?? '', 10);
			return Number.isFinite(parsed) ? parsed : undefined;
		};
		const list = (key: string) => (whole || params.has(key) ? params.getAll(key) : undefined);
		const ids = (key: string) => list(key)?.filter((v) => UUID_REGEX.test(v));
		const size = n(params.get('size'));
		return {
			search: params.get('q') ?? undefined,
			activeTab: params.get('type') ?? undefined,
			signalFilter:
				whole || params.has('signal') ? (params.get('signal') as SignalFilter) || null : undefined,
			sortKey: (params.get('sort') as SortKey) || undefined,
			sortDir: (params.get('dir') as SortDir) || undefined,
			selectedOrganizations: ids('org'),
			selectedTags: ids('tag'),
			page: n(params.get('page')),
			pageSize: size !== undefined && size >= 1 && size <= 100 ? size : undefined
		};
	}

	function handleApplyView(query: string) {
		targetsStore.applyQueryState(parseQuery(new URLSearchParams(query), true));
		targetsStore.reload();
	}

	let showAddModal = $state(false);
	let prefillValue = $state('');
	$effect(() => {
		if (!showAddModal) prefillValue = '';
	});
	let showDeleteDialog = $state(false);
	let targetToDelete = $state<Target | null>(null);
	let isDeleting = $state(false);
	let isRefreshing = $state(false);
	let showImportModal = $state(false);

	let showWhoisDialog = $state(false);
	let whoisTarget = $state<Target | null>(null);
	let whoisInitialTab = $state('overview');

	let showBgpDialog = $state(false);
	let showDnsDialog = $state(false);
	let dnsDialogTarget = $state<Target | null>(null);
	let bgpDialogTarget = $state<Target | null>(null);

	const selectedTargetIds = new SvelteSet<string>();

	function setSelection(ids: Iterable<string> = []) {
		selectedTargetIds.clear();
		for (const id of ids) selectedTargetIds.add(id);
	}

	let deleteMode = $state<'single' | 'bulk'>('single');

	let showScanHistoryModal = $state(false);
	let scanHistoryTarget = $state<Target | null>(null);

	let showLaunchModal = $state(false);
	let launchTargetId = $state<string | undefined>(undefined);
	let launchTargetIds = $state<string[] | undefined>(undefined);

	let showScheduleModal = $state(false);
	let scheduleTargetId = $state<string | undefined>(undefined);

	let showEnrichConfirm = $state(false);
	const ENRICHMENT: Record<
		EnrichmentKind,
		{
			label: string;
			refresh: (id: string) => Promise<unknown>;
			status:
				| 'whois_status'
				| 'dns_status'
				| 'bgp_status'
				| 'infostealer_status'
				| 'mobile_apps_status';
		}
	> = {
		whois: {
			label: ENRICHMENT_LABELS.whois,
			refresh: targetsApi.refreshWhois,
			status: 'whois_status'
		},
		dns: { label: ENRICHMENT_LABELS.dns, refresh: targetsApi.refreshDns, status: 'dns_status' },
		bgp: { label: ENRICHMENT_LABELS.bgp, refresh: targetsApi.refreshBgp, status: 'bgp_status' },
		infostealer: {
			label: ENRICHMENT_LABELS.infostealer,
			refresh: targetsApi.refreshInfostealer,
			status: 'infostealer_status'
		},
		mobile_apps: {
			label: ENRICHMENT_LABELS.mobile_apps,
			refresh: targetsApi.refreshMobileApps,
			status: 'mobile_apps_status'
		}
	};
	let enrichConfirmKind = $state<EnrichmentKind>('whois');
	const enrichKindLabel = $derived(ENRICHMENT[enrichConfirmKind].label);

	$effect(() => {
		const activeProject = projectsStore.activeProject;
		const hasFetched = projectsStore.hasFetched;
		if (activeProject && hasFetched) {
			untrack(() => {
				let changed = false;
				if (!urlReady) {
					const before = targetsStore.toQueryString();
					const otherProject = targetsStore.filters.projectSlug !== activeProject.slug;
					const params = browser ? new URLSearchParams(location.search) : page.url.searchParams;
					targetsStore.applyQueryState(parseQuery(params, otherProject));
					changed = targetsStore.toQueryString() !== before;
					urlReady = true;
				} else if (targetsStore.filters.projectSlug !== activeProject.slug) {
					targetsStore.applyQueryState({ selectedOrganizations: [], selectedTags: [] });
				}
				targetsStore.fetchAll(activeProject.slug, undefined, changed && targetsStore.hasFetched);
			});
		}
	});

	$effect(() => {
		const qs = targetsStore.toQueryString();
		if (!urlReady || !browser) return;
		try {
			replaceState(qs ? `?${qs}` : location.pathname, {});
		} catch {
			// ignore
		}
	});

	$effect(() => {
		const activeProject = projectsStore.activeProject;
		if (!activeProject) return;

		let summaryTimer: ReturnType<typeof setTimeout> | undefined;
		const unsub = sseStore.on<ActivityLog>(
			SSEChannel.project(activeProject.id),
			SSEEventType.ACTIVITY,
			async (event) => {
				if (!event.target_id) return;
				const type = event.event_type ?? '';

				if (!type.endsWith('.completed') && !type.endsWith('.failed')) return;

				clearTimeout(summaryTimer);
				summaryTimer = setTimeout(() => void targetsStore.refreshSummary(), 500);
				try {
					const fresh = await targetsApi.get(event.target_id);
					targetsStore.optimisticUpdateTarget(event.target_id, fresh);
				} catch {
					// ignore
				}
			}
		);

		return () => {
			clearTimeout(summaryTimer);
			unsub();
		};
	});

	let selectAllChecked = $derived<boolean | 'indeterminate'>(
		selectedTargetIds.size === 0
			? false
			: selectedTargetIds.size >= targetsStore.targets.length
				? true
				: 'indeterminate'
	);

	let deleteDialogTitle = $derived(
		deleteMode === 'single' ? 'Delete target' : `Delete ${plural(selectedTargetIds.size, 'target')}`
	);

	let selectedTargetValues = $derived(
		targetsStore.targets.filter((t) => selectedTargetIds.has(t.id)).map((t) => t.target_value)
	);

	const BULK_PREVIEW_LIMIT = 8;

	let deletePreviewValues = $derived(selectedTargetValues.slice(0, BULK_PREVIEW_LIMIT));
	let deletePreviewRemainder = $derived(
		Math.max(0, selectedTargetIds.size - deletePreviewValues.length)
	);

	let bulkDeletePreview = $derived(
		deletePreviewValues.length
			? ` Including ${deletePreviewValues.join(', ')}${deletePreviewRemainder > 0 ? ` and ${deletePreviewRemainder} more` : ''}.`
			: ''
	);

	let deleteDialogDescription = $derived(
		deleteMode === 'single'
			? `Target ${targetToDelete?.target_value ?? ''} and its scans and findings are removed.`
			: `${plural(selectedTargetIds.size, 'target')} and their scans and findings are removed.${bulkDeletePreview}`
	);

	let organizationSummaries = $derived(
		targetsStore.organizations.map((org) => ({
			id: org.id,
			name: org.name,
			slug: org.slug
		}))
	);

	let tagSummaries = $derived(
		targetsStore.tags.map((tag) => ({
			id: tag.id,
			name: tag.name,
			slug: tag.slug,
			color: tag.color
		}))
	);

	const TYPE_TABS = [
		{ key: 'all', label: 'All' },
		...Object.keys(TARGET_TYPE_ICONS_COMPACT).map((key) => ({
			key,
			label: formatTargetTypePlural(key as TargetType)
		}))
	];

	const runs = new TargetRuns();
	const expanded = new SvelteSet<string>();
	let now = $state(Date.now());
	const cursor = new RowCursor('data-target-row-index');
	let compare = $state<{ current: string; baseline: string | null } | null>(null);
	let shortcutsOpen = $state(false);
	let projectId = $derived(projectsStore.activeProject?.id ?? '');
	let rows = $derived(targetsStore.targets);
	let rowIds = $derived(rows.map((t) => t.id).join(','));
	let liveCount = $derived(rows.filter((t) => liveScans.isTargetLive(t.id)).length);
	let loadFailed = $derived(!!targetsStore.loadError && rows.length === 0);
	let emptyProject = $derived(
		targetsStore.hasFetched &&
			!loadFailed &&
			targetsStore.pagination.totalItems === 0 &&
			!targetsStore.hasActiveFilters &&
			targetsStore.filters.activeTab === 'all'
	);
	let showStrip = $derived(
		!emptyProject && (targetsStore.hasFetched ? targetsStore.summaryLoaded : !loadFailed)
	);

	$effect(() => {
		const t = setInterval(() => (now = Date.now()), 1000);
		return () => clearInterval(t);
	});

	$effect(() => {
		const ids = rowIds;
		const pid = projectId;
		void liveScans.completedTick;
		if (!pid || targetsStore.isLoading) return;
		untrack(() => runs.load(pid, ids ? ids.split(',') : []));
	});

	$effect(() => {
		const ids = new Set(rows.map((t) => t.id));
		for (const id of expanded) if (!ids.has(id)) expanded.delete(id);
	});

	function toggleExpand(id: string) {
		if (expanded.has(id)) expanded.delete(id);
		else expanded.add(id);
	}

	function refreshRuns() {
		for (const r of runs.runs.values()) forgetFindings(r.id);
		void runs.load(
			projectId,
			rows.map((t) => t.id)
		);
	}

	function typing(e: KeyboardEvent): boolean {
		const el = e.target as HTMLElement | null;
		return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable);
	}

	const ROW_KEYS = new Set(['Enter', 'o', 's', 'x']);

	function onKey(e: KeyboardEvent) {
		if (e.metaKey || e.ctrlKey || e.altKey) return;
		if (e.key === '/' && !typing(e)) {
			e.preventDefault();
			document.getElementById('target-search')?.focus();
			return;
		}
		if (typing(e) || document.querySelector('[role=dialog],[role=menu]')) return;
		if (
			ROW_KEYS.has(e.key) &&
			(e.target as HTMLElement | null)?.closest('a,button,[role=button],[role=option]')
		)
			return;
		const focused = rows[cursor.index] ?? null;
		switch (e.key) {
			case 'j':
			case 'ArrowDown':
				e.preventDefault();
				cursor.move(1, rows.length);
				break;
			case 'k':
			case 'ArrowUp':
				e.preventDefault();
				cursor.move(-1, rows.length);
				break;
			case 'o':
				if (focused) toggleExpand(focused.id);
				break;
			case 'x':
				if (focused && mayAny(TARGET_SELECTION)) handleTargetSelect(focused.id);
				break;
			case 's':
				if (focused && may(Feature.SCANS)) handleScan(focused);
				break;
			case 'Enter':
				if (focused) goto(ROUTES.target(focused.id));
				break;
			case '?':
				shortcutsOpen = true;
				break;
			case 'Escape':
				if (focused && expanded.has(focused.id)) expanded.delete(focused.id);
				else if (selectedTargetIds.size) clearSelection();
				break;
		}
	}

	const SHORTCUTS: Shortcut[] = [
		['j / k', 'Move between targets'],
		['o', 'Expand or collapse the row'],
		['Enter', 'Open target'],
		['s', 'Scan'],
		['x', 'Select target'],
		['/', 'Search'],
		['Esc', 'Collapse or clear selection']
	];

	let activeChips = $derived.by(() => {
		const chips: { id: string; label: string; color?: string; remove: () => void }[] = [];
		const f = targetsStore.filters;
		if (f.searchQuery.trim()) {
			chips.push({
				id: 'q',
				label: `"${f.searchQuery.trim()}"`,
				remove: () => targetsStore.setSearchQuery('')
			});
		}
		for (const id of f.selectedOrganizations) {
			const org = organizationSummaries.find((o) => o.id === id);
			chips.push({
				id: `org-${id}`,
				label: `Organization: ${org?.name ?? '…'}`,
				remove: () => targetsStore.toggleOrganization(id)
			});
		}
		for (const id of f.selectedTags) {
			const tag = tagSummaries.find((t) => t.id === id);
			chips.push({
				id: `tag-${id}`,
				label: `Tag: ${tag?.name ?? '…'}`,
				color: tag?.color,
				remove: () => targetsStore.toggleTag(id)
			});
		}
		if (f.signalFilter) {
			chips.push({
				id: 'signal',
				label: SIGNAL_LABELS[f.signalFilter],
				remove: () => targetsStore.setSignalFilter(null)
			});
		}
		return chips;
	});
	function openLaunch(targetId?: string) {
		launchTargetId = targetId;
		launchTargetIds = undefined;
		showLaunchModal = true;
	}

	function openLaunchMany(ids: string[]) {
		launchTargetId = undefined;
		launchTargetIds = ids;
		showLaunchModal = true;
	}

	function handleScan(target: Target) {
		openLaunch(target.id);
	}

	function handleSchedule(target: Target) {
		scheduleTargetId = target.id;
		showScheduleModal = true;
	}

	function handleScanAll() {
		openLaunchMany(targetsStore.targets.map((t) => t.id));
	}

	function handleTargetSelect(targetId: string) {
		if (selectedTargetIds.has(targetId)) selectedTargetIds.delete(targetId);
		else selectedTargetIds.add(targetId);
	}

	function handleSelectAll() {
		setSelection(
			selectedTargetIds.size >= targetsStore.targets.length
				? []
				: targetsStore.targets.map((t) => t.id)
		);
	}

	function clearSelection() {
		setSelection();
	}

	function handleBulkScan() {
		openLaunchMany(Array.from(selectedTargetIds));
	}

	function handleBulkDelete() {
		deleteMode = 'bulk';
		showDeleteDialog = true;
	}

	const BULK_ENRICH_CONFIRM_THRESHOLD = 25;

	async function runBulkEnrich(kind: EnrichmentKind) {
		const ids = Array.from(selectedTargetIds);
		if (ids.length === 0) return;
		try {
			const n = await targetsStore.bulkEnrich(ids, kind);
			toast.success(`${ENRICHMENT[kind].label} queued for ${plural(n, 'target')}`);
		} catch {
			toast.error(`${ENRICHMENT[kind].label} not queued`);
		}
	}

	function handleBulkEnrich(kind: EnrichmentKind) {
		if (selectedTargetIds.size === 0) return;
		if (selectedTargetIds.size >= BULK_ENRICH_CONFIRM_THRESHOLD) {
			enrichConfirmKind = kind;
			showEnrichConfirm = true;
			return;
		}
		runBulkEnrich(kind);
	}

	async function handleBulkAddTag(name: string) {
		const ids = Array.from(selectedTargetIds);
		if (ids.length === 0) return;
		try {
			const n = await targetsStore.bulkAddTags(ids, [name]);
			toast.success(`Tag "${name}" added to ${plural(n, 'target')}`);
		} catch {
			toast.error('Tag not added');
		}
	}

	async function handleBulkAddOrg(name: string) {
		const ids = Array.from(selectedTargetIds);
		if (ids.length === 0) return;
		try {
			const n = await targetsStore.bulkAddOrganizations(ids, [name]);
			toast.success(`${plural(n, 'target')} added to "${name}"`);
		} catch {
			toast.error('Organization not added');
		}
	}

	async function handleSelectAllMatching() {
		try {
			const ids = await targetsStore.getMatchingIds();
			setSelection(ids);
			toast.success(`${plural(ids.length, 'target')} selected`);
		} catch {
			toast.error('Targets not selected');
		}
	}

	function handleOpenScanHistory(target: Target) {
		scanHistoryTarget = target;
		showScanHistoryModal = true;
	}

	function handleDeleteTarget(target: Target) {
		targetToDelete = target;
		deleteMode = 'single';
		showDeleteDialog = true;
	}

	function handleWhoisClick(target: Target) {
		whoisTarget = target;
		whoisInitialTab = 'overview';
		showWhoisDialog = true;
	}

	function handleDiscoveriesClick(target: Target) {
		whoisTarget = target;
		whoisInitialTab = 'discoveries';
		showWhoisDialog = true;
	}

	function handleInfraClick(target: Target) {
		whoisTarget = target;
		whoisInitialTab = 'related';
		showWhoisDialog = true;
	}

	async function handleRename(target: Target, name: string) {
		const updated = await targetsStore.updateTarget(target.id, { display_name: name });
		if (updated) toast.success('Target renamed');
		else toast.error('Target not renamed');
	}

	async function handleReEnrich(target: Target, kind: EnrichmentKind) {
		try {
			const spec = ENRICHMENT[kind];
			await spec.refresh(target.id);
			targetsStore.optimisticUpdateTarget(target.id, { [spec.status]: TaskStatus.PENDING });
			toast.success(`${spec.label} refresh started`);
		} catch {
			toast.error(`${ENRICHMENT[kind].label} not queued`);
		}
	}

	function handleBgpClick(target: Target) {
		bgpDialogTarget = target;
		showBgpDialog = true;
	}

	function handleDnsClick(target: Target) {
		dnsDialogTarget = target;
		showDnsDialog = true;
	}

	function handleAddAsTarget(value: string) {
		prefillValue = value;
		showAddModal = true;
	}

	async function confirmDelete() {
		if (deleteMode === 'single' && !targetToDelete) return;
		isDeleting = true;

		if (deleteMode === 'single') {
			const success = await targetsStore.deleteTarget(targetToDelete!.id);
			isDeleting = false;

			if (success) {
				toast.success('Target deleted');
				showDeleteDialog = false;
				targetToDelete = null;
			} else {
				toast.error('Target not deleted');
			}
		} else {
			const ids = Array.from(selectedTargetIds);
			const ok = await targetsStore.deleteTargets(ids);
			isDeleting = false;

			const fail = ids.length - ok;
			if (ok) toast.success(`${plural(ok, 'target')} deleted`);
			if (fail) toast.error(`${plural(fail, 'target')} not deleted`);

			if (ok) {
				showDeleteDialog = false;
				setSelection();
			}
		}
	}

	async function handleRefresh() {
		isRefreshing = true;
		await targetsStore.refresh();
		isRefreshing = false;
		if (targetsStore.error) toast.error(`Targets not refreshed. ${targetsStore.error}`);
	}

	async function handleTabChange(tab: string) {
		await targetsStore.setActiveTab(tab);
		setSelection();
	}

	function handleSearchChange(query: string) {
		targetsStore.setSearchQuery(query);
	}

	function handleOrganizationToggle(orgId: string) {
		targetsStore.toggleOrganization(orgId);
	}

	function handleTagToggle(tagId: string) {
		targetsStore.toggleTag(tagId);
	}

	function handleClearFilters() {
		targetsStore.clearFilters();
	}

	function handleSignalSelect(signal: SignalFilter | null) {
		targetsStore.setSignalFilter(signal);
	}

	function handleSort(key: SortKey) {
		targetsStore.setSort(key);
	}

	function handleExport(format: ExportFormat) {
		const rows = targetsStore.targets;
		if (rows.length === 0) {
			toast.error('No targets to export');
			return;
		}
		downloadTargets(rows, format);
		toast.success(`${plural(rows.length, 'target')} exported as ${format.toUpperCase()}`);
	}

	async function handlePageChange(page: number) {
		await targetsStore.setPage(page);
		setSelection();
	}

	async function handlePageSizeChange(size: number) {
		await targetsStore.setPageSize(size);
		setSelection();
	}
</script>

<svelte:head><title>{pageTitle(routeLabels.targets)}</title></svelte:head>

<svelte:window onkeydown={onKey} />

{#snippet sortHead(label: string, key: SortKey, cls: string)}
	<div
		role="columnheader"
		class={cls}
		aria-sort={targetsStore.filters.sortKey === key
			? targetsStore.filters.sortDir === 'desc'
				? 'descending'
				: 'ascending'
			: undefined}
	>
		<button
			type="button"
			class="{cls} relative after:absolute after:inset-x-0 after:-inset-y-2 items-center gap-1 text-left tracking-wide uppercase hover:text-foreground {targetsStore
				.filters.sortKey === key
				? 'text-foreground'
				: ''}"
			onclick={() => handleSort(key)}
		>
			{label}
			{#if targetsStore.filters.sortKey === key}
				{#if targetsStore.filters.sortDir === 'desc'}<ArrowDown class="size-3" />{:else}<ArrowUp
						class="size-3"
					/>{/if}
			{/if}
		</button>
	</div>
{/snippet}

<div class="flex flex-col gap-6">
	<PageHeader title={routeLabels.targets} />

	{#if projectsStore.activeProject}
		<ProjectEstateTray
			projectId={projectsStore.activeProject.id}
			onAdded={() => targetsStore.refresh()}
		/>
	{/if}

	<Card.Root class="gap-0 overflow-hidden py-0">
		{#if showStrip}
			<TargetsStrip
				loading={!targetsStore.hasFetched}
				summary={targetsStore.signalSummary}
				live={liveCount}
				active={targetsStore.filters.signalFilter}
				onSignal={handleSignalSelect}
			/>
		{/if}

		{#if !emptyProject}
			<div class="flex flex-wrap items-center justify-between gap-2 border-b px-2">
				<CountTabs
					tabs={TYPE_TABS}
					value={targetsStore.filters.activeTab}
					counts={targetsStore.hasFetched && targetsStore.countsLoaded
						? (targetsStore.counts as unknown as Record<string, number>)
						: null}
					onChange={handleTabChange}
				/>
				<div class="ml-auto flex items-center gap-2 py-1.5 pr-2">
					{#if targetsStore.hasFetched && rows.length > 0}
						<GrantedControl feature={Feature.SCANS}>
							{#snippet children({ denied, props })}
								<Button
									{...props}
									variant="outline"
									size="sm"
									disabled={denied}
									onclick={handleScanAll}
								>
									<Play class="size-4" /> Scan {rows.length}
								</Button>
							{/snippet}
						</GrantedControl>
					{/if}
					<GrantedControl feature={Feature.TARGETS}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								variant="outline"
								size="sm"
								disabled={denied}
								onclick={() => (showImportModal = true)}
							>
								<Upload class="size-4" /> Import
							</Button>
						{/snippet}
					</GrantedControl>
					<GrantedControl feature={Feature.TARGETS}>
						{#snippet children({ denied, props })}
							<Button {...props} size="sm" disabled={denied} onclick={() => (showAddModal = true)}>
								<Plus class="size-4" /> Add target
							</Button>
						{/snippet}
					</GrantedControl>
				</div>
			</div>

			<div class="flex flex-wrap items-center gap-2 border-b px-4 py-3">
				<div class="min-w-[min(100%,26rem)] flex-1">
					<TargetFilters
						searchQuery={targetsStore.filters.searchQuery}
						onSearchChange={handleSearchChange}
						organizations={organizationSummaries}
						selectedOrganizations={targetsStore.filters.selectedOrganizations}
						onOrganizationToggle={handleOrganizationToggle}
						tags={tagSummaries}
						selectedTags={targetsStore.filters.selectedTags}
						onTagToggle={handleTagToggle}
					/>
				</div>
				<div class="ml-auto flex flex-wrap items-center gap-2">
					<TargetViewsMenu currentQuery={targetsStore.toQueryString()} onApply={handleApplyView} />
					<TargetViewControls
						sortKey={targetsStore.filters.sortKey}
						sortDir={targetsStore.filters.sortDir}
						onSort={handleSort}
						onExport={handleExport}
						exportDisabled={rows.length === 0}
					/>
					<DropdownMenu.Root>
						<DropdownMenu.Trigger>
							{#snippet child({ props })}
								<Button
									{...props}
									variant="outline"
									size="icon-sm"
									aria-label="Columns and density"
								>
									<Columns3 class="size-4" />
								</Button>
							{/snippet}
						</DropdownMenu.Trigger>
						<DropdownMenu.Content align="end" class="w-64">
							<DropdownMenu.Label>Columns</DropdownMenu.Label>
							{#each TARGET_COLUMNS as c (c)}
								<DropdownMenu.CheckboxItem
									checked={targetPrefs.shows(c)}
									onCheckedChange={() => targetPrefs.toggle(c)}
									closeOnSelect={false}
								>
									{TARGET_COLUMN_LABELS[c]}
									{#if targetPrefs.folded(c) && !FOLDED_INTO_TARGET.has(c)}
										<span class="ms-auto text-2xs text-muted-foreground">Hidden at this width</span>
									{/if}
								</DropdownMenu.CheckboxItem>
							{/each}
							<DropdownMenu.Separator />
							<DropdownMenu.Label>Density</DropdownMenu.Label>
							<DropdownMenu.RadioGroup
								value={targetPrefs.density}
								onValueChange={(v) => (targetPrefs.density = asDensity(v))}
							>
								<DropdownMenu.RadioItem value="cozy">Comfortable</DropdownMenu.RadioItem>
								<DropdownMenu.RadioItem value="compact">Compact</DropdownMenu.RadioItem>
							</DropdownMenu.RadioGroup>
						</DropdownMenu.Content>
					</DropdownMenu.Root>
					<Hint text="Refresh">
						{#snippet child(props)}
							<Button
								{...props}
								variant="outline"
								size="icon-sm"
								aria-label="Refresh"
								onclick={handleRefresh}
								disabled={isRefreshing}
							>
								<RefreshCw class="size-4 {isRefreshing ? 'animate-spin' : ''}" />
							</Button>
						{/snippet}
					</Hint>
					<Hint text="Keyboard shortcuts">
						{#snippet child(props)}
							<Button
								{...props}
								variant="outline"
								size="icon-sm"
								class="hidden sm:inline-flex"
								aria-label="Keyboard shortcuts"
								onclick={() => (shortcutsOpen = true)}
							>
								<Keyboard class="size-4" />
							</Button>
						{/snippet}
					</Hint>
				</div>
			</div>

			<FilterChips
				chips={activeChips}
				onRemove={(chip) => chip.remove()}
				onClear={handleClearFilters}
			/>
		{/if}

		{#if loadFailed}
			<EmptyState
				bare
				icon={TriangleAlert}
				title="Targets not loaded"
				description={targetsStore.loadError ?? undefined}
			>
				<Button
					size="sm"
					variant="outline"
					disabled={targetsStore.isLoading}
					onclick={() => targetsStore.reload()}>Retry</Button
				>
			</EmptyState>
		{:else if !targetsStore.hasFetched || (targetsStore.isLoading && rows.length === 0)}
			<TargetsSkeleton />
		{:else if rows.length === 0}
			<TargetEmptyState
				hasFilters={targetsStore.hasActiveFilters}
				onAddTarget={emptyProject ? () => (showAddModal = true) : undefined}
				onImport={emptyProject ? () => (showImportModal = true) : undefined}
				onClearFilters={handleClearFilters}
			/>
		{:else}
			<div
				class="@container/targets w-full"
				role="table"
				aria-label="Targets"
				bind:clientWidth={targetPrefs.width}
				{@attach cursor.track}
			>
				<div
					class="flex items-center gap-3 border-b bg-muted/20 px-4 py-2 text-2xs font-medium tracking-wide text-muted-foreground uppercase"
					role="row"
				>
					{#if mayAny(TARGET_SELECTION)}
						<div role="columnheader" class={TCOL.select}>
							<Checkbox
								checked={selectAllChecked === true}
								indeterminate={selectAllChecked === 'indeterminate'}
								onCheckedChange={handleSelectAll}
								aria-label="Select all targets on this page"
							/>
						</div>
					{/if}
					{@render sortHead('Target', 'name', `${TCOL.target} flex`)}
					{#if targetPrefs.fits('run')}<div role="columnheader" class={TCOL.run}>Last run</div>{/if}
					{#if targetPrefs.fits('findings')}<div role="columnheader" class={TCOL.findings}>
							Findings
						</div>{/if}
					{#if targetPrefs.fits('assets')}<div role="columnheader" class={TCOL.assets}>
							Assets
						</div>{/if}
					{#if targetPrefs.fits('change')}<div role="columnheader" class={TCOL.change}>
							Change
						</div>{/if}
					{#if targetPrefs.fits('organizations')}<div
							role="columnheader"
							class={TCOL.organizations}
						>
							Organizations
						</div>{/if}
					{#if targetPrefs.fits('tags')}<div role="columnheader" class={TCOL.tags}>Tags</div>{/if}
					<div role="columnheader" class={TCOL.actions}><span class="sr-only">Actions</span></div>
				</div>
				{#each rows as target, i (target.id)}
					<TargetRow
						{projectId}
						{target}
						run={runs.runs.get(target.id)}
						trend={runs.trends.get(target.id)}
						loaded={runs.known.has(target.id)}
						failed={runs.failed && !runs.known.has(target.id)}
						{now}
						index={i}
						expanded={expanded.has(target.id)}
						focused={cursor.index === i}
						selected={selectedTargetIds.has(target.id)}
						scanning={liveScans.isTargetLive(target.id)}
						onToggle={() => toggleExpand(target.id)}
						onSelect={() => handleTargetSelect(target.id)}
						onScan={() => handleScan(target)}
						onSchedule={() => handleSchedule(target)}
						onHistory={() => handleOpenScanHistory(target)}
						onCompare={(run) => (compare = { current: run.id, baseline: null })}
						onDelete={() => handleDeleteTarget(target)}
						onRename={(name) => handleRename(target, name)}
						onReEnrich={(kind) => handleReEnrich(target, kind)}
						onWhois={() => handleWhoisClick(target)}
						onDiscoveries={() => handleDiscoveriesClick(target)}
						onBgp={() => handleBgpClick(target)}
						onDns={() => handleDnsClick(target)}
						onInfra={() => handleInfraClick(target)}
						onChanged={refreshRuns}
					/>
				{/each}
			</div>

			<ResultsPagination
				total={targetsStore.pagination.totalItems}
				page={targetsStore.pagination.currentPage - 1}
				pageSize={targetsStore.pagination.pageSize}
				noun="target"
				sizes={[10, 20, 25, 50, 100]}
				onPage={(p) => handlePageChange(p + 1)}
				onPageSize={handlePageSizeChange}
			>
				{#snippet actions()}
					{#if selectedTargetIds.size >= rows.length && selectedTargetIds.size < targetsStore.pagination.totalItems}
						<Button
							variant="link"
							size="sm"
							class="hit-24 h-auto px-0 text-xs"
							onclick={handleSelectAllMatching}
						>
							Select all {targetsStore.pagination.totalItems} matching
						</Button>
					{/if}
				{/snippet}
			</ResultsPagination>
		{/if}
	</Card.Root>
</div>

<CompareSheet
	{projectId}
	current={compare?.current ?? null}
	baseline={compare?.baseline ?? null}
	onClose={() => (compare = null)}
/>

<ShortcutsDialog bind:open={shortcutsOpen} shortcuts={SHORTCUTS} />

<AddTargetModal bind:open={showAddModal} initialValue={prefillValue} />
<ImportTargetsModal bind:open={showImportModal} />

<LaunchDialog
	bind:open={showLaunchModal}
	targetId={launchTargetId}
	targetIds={launchTargetIds}
	onClose={() => {
		showLaunchModal = false;
		launchTargetId = undefined;
		launchTargetIds = undefined;
	}}
/>

<ScheduleModal
	bind:open={showScheduleModal}
	presetTargetIds={scheduleTargetId ? [scheduleTargetId] : undefined}
	onClose={() => {
		showScheduleModal = false;
		scheduleTargetId = undefined;
	}}
/>

<ScanHistoryModal
	bind:open={showScanHistoryModal}
	target={scanHistoryTarget}
	onOpenChange={(open) => (showScanHistoryModal = open)}
/>

<ConfirmDialog
	destructive
	confirmLabel="Delete"
	loadingLabel="Deleting"
	bind:open={showDeleteDialog}
	title={deleteDialogTitle}
	description={deleteDialogDescription}
	loading={isDeleting}
	onOpenChange={(open) => (showDeleteDialog = open)}
	onConfirm={confirmDelete}
/>

<BulkActionBar
	selectedCount={selectedTargetIds.size}
	tags={tagSummaries}
	organizations={organizationSummaries}
	onScan={handleBulkScan}
	onDelete={handleBulkDelete}
	onClear={clearSelection}
	onEnrich={handleBulkEnrich}
	onAddTag={handleBulkAddTag}
	onAddOrg={handleBulkAddOrg}
/>

<WhoisDetailDialog
	bind:open={showWhoisDialog}
	recordId={whoisTarget?.whois_record_id}
	targetId={whoisTarget?.id}
	targetValue={whoisTarget?.target_value}
	targetType={whoisTarget?.target_type}
	initialTab={whoisInitialTab}
	onOpenChange={(open) => (showWhoisDialog = open)}
/>

<BgpDetailDialog
	bind:open={showBgpDialog}
	targetId={bgpDialogTarget?.id}
	targetValue={bgpDialogTarget?.target_value}
	targetType={bgpDialogTarget?.target_type}
	onOpenChange={(o) => (showBgpDialog = o)}
	onAddAsTarget={handleAddAsTarget}
/>

<DnsDetailDialog
	open={showDnsDialog}
	targetId={dnsDialogTarget?.id ?? null}
	targetValue={dnsDialogTarget?.target_value ?? null}
	onOpenChange={(v) => (showDnsDialog = v)}
/>

<ConfirmDialog
	bind:open={showEnrichConfirm}
	title="Re-run {enrichKindLabel} for {selectedTargetIds.size} targets"
	description="{enrichKindLabel} lookups are queued for {selectedTargetIds.size} targets. Lookups are rate-limited."
	confirmLabel="Queue {enrichKindLabel}"
	onOpenChange={(o) => (showEnrichConfirm = o)}
	onConfirm={() => {
		showEnrichConfirm = false;
		runBulkEnrich(enrichConfirmKind);
	}}
/>
