<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { RowCursor } from './table/row-cursor.svelte';
	import ShortcutsDialog, { type Shortcut } from '$lib/components/shortcuts-dialog.svelte';
	import { page as appPage } from '$app/state';
	import { goto } from '$app/navigation';
	import { ROUTES } from '$lib/config/routes';
	import { onDestroy, untrack } from 'svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import { seedKindFor, selectionLabel } from '$lib/utilities/rechecks';
	import { rechecks } from '$lib/stores/rechecks.svelte';
	import { MAX_RUN_TEMPLATES, startRescan } from '$lib/utilities/rechecks';
	import { SURFACE, SurfaceDimension, type ResultTab } from '$lib/config/surface';
	import { SvelteSet, SvelteURLSearchParams } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import Settings2 from '@lucide/svelte/icons/settings-2';
	import SquareKanban from '@lucide/svelte/icons/square-kanban';
	import Tags from '@lucide/svelte/icons/tags';
	import SearchX from '@lucide/svelte/icons/search-x';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import X from '@lucide/svelte/icons/x';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';

	import * as Card from '$lib/components/ui/card';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import CountTabs from '$lib/components/count-tabs.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';

	import QueryBar from './query-bar/query-bar.svelte';
	import GroupList from './table/group-list.svelte';
	import ListHeader from './table/list-header.svelte';
	import {
		inPopover,
		onControl,
		asDensity,
		DEFAULT_DENSITY,
		type Density,
		readPref,
		rowPadding,
		selectAllState,
		writePref,
		type TableColumn,
		fitColumns,
		trackWidth
	} from './table/columns';
	import ResultsPagination from './table/results-pagination.svelte';
	import CoverageStrip from './vulnerabilities/coverage-strip.svelte';
	import FilterToolbar from './table/filter-toolbar.svelte';
	import ViewControls from './table/view-controls.svelte';
	import type { FacetSpec, SignalSpec } from './table/filter-toolbar';
	import { holdsNew, newSignal, overlaps, withNew } from './table/suggestions';
	import { createSuggestions } from './table/suggestions.svelte';
	import ScansWindow from './table/scans-window.svelte';
	import IssueInstances from './vulnerabilities/issue-instances.svelte';
	import SelectionBar from './table/selection-bar.svelte';
	import RowSelectionBar from './table/row-selection-bar.svelte';
	import RescanAction from './table/rescan-action.svelte';
	import ProxySend from './endpoints/proxy-send.svelte';
	import { handoffToProxy } from './endpoints/proxy';
	import { connectors as connectorStore } from '$lib/stores/connectors.svelte';
	import { MAX_HANDOFF, SEND_SHORTCUT, type ActionKind } from '$lib/config/connectors';
	import FileIssuesDialog from '$lib/components/issue-trackers/file-issues-dialog.svelte';
	import type { SeedPick, SeedSelection } from '$lib/types/recheck';
	import IssueRow from './vulnerabilities/issue-row.svelte';
	import FindingRow from './vulnerabilities/findings/finding-row.svelte';
	import FindingsStrip from './vulnerabilities/findings/findings-strip.svelte';
	import { FCOL } from './vulnerabilities/findings/columns';
	import { forgetPeeks } from './vulnerabilities/findings/peek';
	import {
		BRIEF_TABS,
		FINDING_COLUMNS,
		FINDING_COLUMN_LABELS,
		findingBriefTabs,
		findingPrefs,
		type FindingColumn
	} from './vulnerabilities/findings/prefs.svelte';
	import VulnerabilityDetailSheet from './vulnerability-detail-sheet.svelte';
	import FindingTimeline from './vulnerabilities/timeline/finding-timeline.svelte';
	import CheckMatrix from './vulnerabilities/timeline/check-matrix.svelte';
	import {
		CHECK_FLAG_HELP,
		CHECK_FLAG_LABELS,
		CHECK_FLAG_ORDER,
		CHECK_SORTS,
		DEFAULT_CHECK_SORT,
		DEFAULT_FINDING_SORT,
		DEFAULT_TIMELINE_WINDOW,
		FINDING_GROUP_HELP,
		FINDING_GROUP_LABELS,
		FINDING_GROUP_ORDER,
		FINDING_MODE_LABELS,
		FINDING_SORTS,
		FINDINGS_TIMELINE_VIEW,
		CheckSort,
		FindingSort,
		FindingTimelineMode,
		TIMELINE_WINDOWS,
		type CheckFlag,
		type FindingGroup
	} from '$lib/config/timeline';
	import type { FindingLifespan, FindingTimelineResult } from '$lib/types/timeline';
	import { ISSUE_COLUMNS, ISSUE_LEAD_COLUMNS, VULN_LEAD_COLUMNS } from './vulnerabilities/columns';

	import { vulnerabilitiesApi } from '$lib/api/vulnerabilities';
	import { vulnQuerySchema } from '$lib/stores/query-schema.svelte';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import {
		SEVERITY_LABELS,
		SEVERITY_ORDER,
		SUPPRESSED_STATES,
		VULN_STATE_LABELS,
		VULN_STATE_KEYS,
		VulnState
	} from '$lib/config/vulnerabilities';
	import { EVIDENCE_LABELS, Evidence } from '$lib/config/evidence';
	import {
		hideLabel,
		excludeToken,
		appendTokens,
		appendToken,
		exactToken,
		type Facet
	} from '$lib/utilities/scan-insights';
	import {
		compileVulnQuery,
		emptyVulnQuery,
		facetsAsRecord,
		findingTypeLabel,
		rescanSeed,
		vulnActiveFacetCount,
		vulnQueryChips,
		DEFAULT_VULN_VIEW,
		EMPTY_VULN_FACETS,
		ISSUE_SORTS,
		VULN_SORTS,
		VULN_VIEWS,
		type IssueRead,
		type ScanVulnerabilities,
		type VulnFacetSet,
		type VulnQuery,
		type VulnView,
		type VulnerabilityRead
	} from '$lib/utilities/vulns';
	import type { QueryError, QueryGroups, QueryLeads } from '$lib/types/asset-query';
	import { lowerFirst, pluralLabel } from '$lib/utilities/strings';
	import { locationTokensFromUrl } from '$lib/utilities/endpoints';
	import { RESULTS_PAGE_SIZE, SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import { afterPause } from '$lib/utilities/debounce';
	import { keyTaken, topLayer } from '$lib/utilities/layers';
	import { UrlSync, onPopSearch } from '$lib/utilities/url-history.svelte';
	import { LiveRefresh } from '$lib/utilities/live-results';
	import { TabCounts } from '$lib/utilities/tab-counts.svelte';

	interface Props {
		scanId: string;
		projectWide?: boolean;
		targetType?: string;
		active?: boolean;
		revision?: number;
		onTab?: (tab: ResultTab, filter?: string) => void;
		onScanTotal?: (total: number) => void;
		query?: VulnQuery;
		/** a census run, which offers the Timeline view */
		census?: boolean;
	}

	let {
		scanId,
		projectWide = false,
		targetType = '',
		active = true,
		revision = 0,
		onTab,
		onScanTotal,
		census = false,
		query = $bindable({
			...emptyVulnQuery(),
			search: appPage.url.searchParams.get('vuln_q') ?? ''
		})
	}: Props = $props();

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const EP = SURFACE[SurfaceDimension.ENDPOINTS];

	const VULN = SURFACE[SurfaceDimension.VULNERABILITIES];

	let projectId = $derived(projectsStore.activeProject?.id ?? '');
	let ready = $derived(projectWide ? Boolean(projectId) : Boolean(scanId));

	const DEFAULT_SORT = { key: 'risk', dir: -1 as const };
	const INSTANCE_PAGE = 100;
	const TIMELINE = FINDINGS_TIMELINE_VIEW;
	const timelineOffered = () => !projectWide && census && Boolean(scanId);
	const VIEW_KEYS = new Set<string>(VULN_VIEWS.map((v) => v.key));
	function viewFrom(raw: string | null | undefined): VulnView | null {
		if (!raw || !VIEW_KEYS.has(raw)) return null;
		if (raw === TIMELINE && !timelineOffered()) return null;
		return raw as VulnView;
	}
	function modeFrom(raw: string | null): FindingTimelineMode {
		return raw === FindingTimelineMode.CHECKS
			? FindingTimelineMode.CHECKS
			: FindingTimelineMode.LIFESPANS;
	}
	function windowFrom(raw: string | null): number | null {
		const n = Number(raw);
		return (TIMELINE_WINDOWS as readonly number[]).includes(n) ? n : null;
	}
	function flagFrom(raw: string | null, m: FindingTimelineMode): FindingGroup | CheckFlag | null {
		const order: string[] =
			m === FindingTimelineMode.CHECKS ? CHECK_FLAG_ORDER : FINDING_GROUP_ORDER;
		return order.includes(raw ?? '') ? (raw as FindingGroup | CheckFlag) : null;
	}
	const timelineSort = (m: FindingTimelineMode) =>
		m === FindingTimelineMode.CHECKS ? { ...DEFAULT_CHECK_SORT } : { ...DEFAULT_FINDING_SORT };

	const initial = appPage.url.searchParams;
	const initialSort = initial.get('vuln_sort')?.split(':') ?? [];
	const initialView = viewFrom(initial.get('vuln_view'));

	const startView =
		initialView ??
		viewFrom(readPref<VulnView>(STORAGE_KEYS.vulnsView, DEFAULT_VULN_VIEW)) ??
		DEFAULT_VULN_VIEW;
	let view = $state<VulnView>(startView);
	let timelineMode = $state<FindingTimelineMode>(modeFrom(initial.get('vuln_mode')));
	let timelineWindow = $state<number>(
		windowFrom(initial.get('vuln_window')) ??
			readPref(STORAGE_KEYS.vulnsTimelineWindow, DEFAULT_TIMELINE_WINDOW)
	);
	let timelineFlag = $state<FindingGroup | CheckFlag | null>(
		initialView === TIMELINE
			? flagFrom(initial.get('vuln_flag'), modeFrom(initial.get('vuln_mode')))
			: null
	);
	let strips = $state<FindingTimelineResult | null>(null);
	let density = $state<Density>(asDensity(readPref(STORAGE_KEYS.vulnsDensity, DEFAULT_DENSITY)));
	let pageSize = $state<number>(readPref(STORAGE_KEYS.vulnsPageSize, RESULTS_PAGE_SIZE));
	let sort = $state<{ key: string; dir: 1 | -1 }>(
		initialSort[0]
			? { key: initialSort[0], dir: initialSort[1] === 'desc' ? -1 : 1 }
			: startView === TIMELINE
				? timelineSort(modeFrom(initial.get('vuln_mode')))
				: { ...DEFAULT_SORT }
	);
	let pageIndex = $state(Math.max(0, Number(initial.get('vuln_page') ?? 1) - 1));
	$effect(() => writePref(STORAGE_KEYS.vulnsTimelineWindow, timelineWindow));

	let items = $state<VulnerabilityRead[]>([]);
	let issues = $state<IssueRead[]>([]);
	let total = $state(0);
	let totalCapped = $state(false);
	let queryError = $state<QueryError | null>(null);
	let queryReady = $state(true);
	let loading = $state(true);
	let refreshing = $state(false);
	let errored = $state(false);
	let loadError = $state<string | null>(null);
	let facets = $state<VulnFacetSet>(EMPTY_VULN_FACETS);
	let facetsLoaded = $state(false);
	let facetsFailed = $state(false);
	let overview = $state<ScanVulnerabilities | null>(null);
	let overviewFailed = $state(false);
	const expanded = new SvelteSet<string>();
	let shortcutsOpen = $state(false);
	let leadSet = $state<QueryLeads | null>(null);
	let groupBy = $state<string>(initial.get('vuln_group') ?? '');
	let groupSet = $state<QueryGroups | null>(null);
	let groupFailed = $state(false);
	let groupLoading = $state(false);
	let groupReq = 0;

	let expandedId = $state<string | null>(null);
	let instancesSig = '';
	let pendingVuln = initial.get('vuln');
	let instances = $state<VulnerabilityRead[]>([]);
	let instancesTotal = $state(0);
	let instancesLoading = $state(false);
	let instanceLimit = $state(INSTANCE_PAGE);
	let instanceReq = 0;

	let selected = $state<VulnerabilityRead | null>(null);
	let drawerOpen = $state(false);
	const rowCursor = new RowCursor('data-vuln-row-index');
	let queryBar = $state<ReturnType<typeof QueryBar> | null>(null);
	let pendingSelect: 'first' | 'last' | null = null;
	let bulkBusy = $state(false);
	const checkedIds = new SvelteSet<string>();

	let seen = $state(false);
	$effect(() => {
		if (active) seen = true;
	});

	let isIssues = $derived(view === 'issues');
	let timeline = $derived(view === TIMELINE);
	let byCheck = $derived(timeline && timelineMode === FindingTimelineMode.CHECKS);
	let rowCount = $derived(
		isIssues ? issues.length : byCheck ? (strips?.checks.length ?? 0) : items.length
	);
	const GROUP_TABS = [
		{ key: 'all', label: 'All' },
		...FINDING_GROUP_ORDER.map((g) => ({ key: g, label: FINDING_GROUP_LABELS[g] }))
	];
	const CHECK_TABS = [
		{ key: 'all', label: 'All' },
		...CHECK_FLAG_ORDER.map((f) => ({ key: f, label: CHECK_FLAG_LABELS[f] }))
	];
	let flagTabs = $derived(byCheck ? CHECK_TABS : GROUP_TABS);
	let flagCounts = $derived(strips && !strips.error ? strips.counts : null);
	let flagHelp = $derived(
		timelineFlag
			? byCheck
				? CHECK_FLAG_HELP[timelineFlag as CheckFlag]
				: FINDING_GROUP_HELP[timelineFlag as FindingGroup]
			: ''
	);
	let typeLabel = $derived(findingTypeLabel(query.scanners));
	let typePlural = $derived(pluralLabel(typeLabel));
	let issueLead = $derived(ISSUE_LEAD_COLUMNS.map((c) => ({ ...c, label: typeLabel })));
	let sorts = $derived.by(() => {
		if (isIssues) return ISSUE_SORTS;
		const options = timeline ? (byCheck ? CHECK_SORTS : FINDING_SORTS) : VULN_SORTS;
		const key = timeline ? (byCheck ? CheckSort.NAME : FindingSort.NAME) : 'template';
		return options.map((s) => (s.key === key ? { ...s, label: typeLabel } : s));
	});
	let pageCount = $derived(Math.max(1, Math.ceil(total / pageSize)));
	let sheetItems = $derived(isIssues ? instances : items);
	let selectedIndex = $derived(selected ? sheetItems.findIndex((v) => v.id === selected?.id) : -1);
	let sheetTotal = $derived(isIssues ? instancesTotal : total);
	let findingColumns = $derived<TableColumn[]>(
		FINDING_COLUMNS.map((key) => ({ key, label: FINDING_COLUMN_LABELS[key], width: '' }))
	);
	let findingVisible = $derived(FINDING_COLUMNS.filter((c) => findingPrefs.shows(c)));
	let checkedCount = $derived(
		isIssues
			? issues.filter((i) => checkedIds.has(i.template_id)).length
			: items.filter((v) => checkedIds.has(v.id)).length
	);
	let selectAllChecked = $derived(selectAllState(checkedCount, rowCount));
	let filtered = $derived(vulnActiveFacetCount(query) > 0 || !!query.search);
	let chips = $derived(vulnQueryChips(query));
	const facetOptions = (list: VulnFacetSet[keyof VulnFacetSet]) =>
		list.map((f) => ({ value: f.name, label: f.label ?? f.name, count: f.count }));
	const listFacet = (
		key: 'templates' | 'tags' | 'hosts' | 'protocols' | 'scanners',
		label: string,
		list: VulnFacetSet[keyof VulnFacetSet],
		mono = false
	): FacetSpec => ({
		key,
		label,
		options: facetOptions(list),
		selected: query[key],
		onChange: (next) => setQuery({ ...query, [key]: next }),
		mono,
		loading: !facetsLoaded && !facetsFailed
	});
	let views = $derived(VULN_VIEWS.filter((v) => v.key !== TIMELINE || timelineOffered()));
	let toolbarFacets = $derived.by((): FacetSpec[] => {
		const counts = new Map(facets.severity.map((f) => [f.name, f.count]));
		const specs: FacetSpec[] = [
			{
				key: 'severities',
				label: 'Severity',
				options: SEVERITY_ORDER.map((sev) => ({
					value: sev,
					label: SEVERITY_LABELS[sev] ?? sev,
					count: counts.get(sev) ?? 0
				})),
				selected: query.severities,
				onChange: (next) => setQuery({ ...query, severities: next })
			},
			listFacet('templates', typeLabel, facets.template, true),
			listFacet('tags', 'Category', facets.tag),
			listFacet('hosts', WEB.noun, facets.host, true)
		];
		if (facets.protocol.length > 1 || query.protocols.length)
			specs.push(listFacet('protocols', 'Type', facets.protocol));
		if (facets.scanner.length > 1 || query.scanners.length)
			specs.push(listFacet('scanners', 'Scanner', facets.scanner));
		return specs;
	});
	let toolbarSignals = $derived.by((): SignalSpec[] => {
		const flag = (key: keyof VulnQuery, label: string) => ({
			key,
			label,
			on: Boolean(query[key]),
			onToggle: () => setQuery({ ...query, [key]: !query[key] })
		});
		return [
			newSignal(
				query.search,
				(search) => setQuery({ ...query, search, newOnly: false }),
				query.newOnly
			),
			flag('kevOnly', 'Known exploited'),
			flag('cveOnly', 'Has a CVE'),
			flag('corroboratedOnly', EVIDENCE_LABELS[Evidence.CROSS_CHECKED]),
			flag('provenOnly', EVIDENCE_LABELS[Evidence.PROVEN]),
			{
				key: 'info',
				label: 'Info hidden',
				on: !query.includeInfo,
				onToggle: () => setQuery({ ...query, includeInfo: !query.includeInfo })
			}
		];
	});
	const leadSuggestions = createSuggestions({
		leads: () => leadSet?.leads ?? [],
		search: () => query.search,
		onSearch: (search) => setQuery({ ...query, search }),
		overlapping: () =>
			overlaps([
				[/\bseverity:|\bcvss/, query.severities.length > 0],
				[/\bis:kev\b|\bis:exploitable\b/, query.kevOnly],
				[/\bis:cross-checked\b/, query.corroboratedOnly],
				[/\bevidence:proven\b/, query.provenOnly],
				[/\bis:new\b|\bseen:/, query.newOnly || holdsNew(query.search)],
				[/\bis:cve\b/, query.cveOnly],
				[/\btag:/, query.tags.length > 0],
				[/\bhost:/, query.hosts.length > 0],
				[/\btemplate:/, query.templates.length > 0]
			]),
		total: () => total,
		leadTotal: () => leadSet?.total ?? null,
		countable: () => !timeline && !isIssues,
		ready: () => ready,
		scope: () => `${projectId}:${scanId}:${leadSig}`,
		count: (queries) => vulnerabilitiesApi.counts(projectId, scanId, queries, leadFilter)
	});
	let toolbarExtras = $derived(leadSuggestions.applied);
	function clearFilters() {
		const search = leadSuggestions.cleared();
		setQuery({
			...emptyVulnQuery(),
			search: withNew(search, false),
			includeSuppressed: query.includeSuppressed,
			states: query.states
		});
	}
	let rowPad = $derived(rowPadding(density));
	let term = $derived(query.search.trim().includes(':') ? '' : query.search.trim());
	let severityCounts = $derived.by(() => {
		if (isIssues) {
			if (!facetsLoaded) return null;
			return Object.fromEntries(facets.issue_severity.map((f) => [f.name, f.count]));
		}
		if (!overview) return null;
		return Object.fromEntries(overview.by_severity.map((c) => [c.severity, c.count]));
	});
	const REVIEW_TABS = [
		{ key: 'active', label: 'Active' },
		{ key: VulnState.OPEN, label: VULN_STATE_LABELS[VulnState.OPEN] },
		{ key: VulnState.CONFIRMED, label: VULN_STATE_LABELS[VulnState.CONFIRMED] },
		{ key: VulnState.FALSE_POSITIVE, label: VULN_STATE_LABELS[VulnState.FALSE_POSITIVE] },
		{ key: VulnState.ACCEPTED, label: VULN_STATE_LABELS[VulnState.ACCEPTED] },
		{ key: 'all', label: 'All' }
	];
	let reviewTab = $derived(
		query.states.length === 1
			? query.states[0]
			: query.states.length === 0
				? query.includeSuppressed
					? 'all'
					: 'active'
				: ''
	);
	const tabCounts = new TabCounts();
	let tabQuery = $derived({ ...query, states: [], includeSuppressed: true });
	let tabFiltered = $derived(
		vulnActiveFacetCount({ ...tabQuery, includeSuppressed: false }) > 0 || !!tabQuery.search.trim()
	);
	let reviewCounts = $derived.by(() => {
		if (isIssues) return null;
		if (tabFiltered) return tabCounts.counts;
		if (!facetsLoaded) return null;
		const m: Record<string, number> = {};
		for (const f of facets.state) m[f.name] = f.count;
		m.all = facets.state.reduce((n, f) => n + f.count, 0);
		m.active = facets.state
			.filter((f) => !SUPPRESSED_STATES.includes(f.name))
			.reduce((n, f) => n + f.count, 0);
		return m;
	});
	let ranScan = $derived(overview?.ran ?? false);
	let noun = $derived(isIssues || byCheck ? lowerFirst(typeLabel) : VULN.noun);
	let nounPlural = $derived(isIssues || byCheck ? lowerFirst(typePlural) : VULN.nounPlural);

	$effect(() => writePref(STORAGE_KEYS.vulnsDensity, density));
	$effect(() => writePref(STORAGE_KEYS.vulnsPageSize, pageSize));
	$effect(() => writePref(STORAGE_KEYS.vulnsView, view));
	$effect(() => {
		const ids = new Set(isIssues ? issues.map((i) => i.template_id) : items.map((v) => v.id));
		for (const id of checkedIds) if (!ids.has(id)) checkedIds.delete(id);
		for (const id of expanded) if (!ids.has(id)) expanded.delete(id);
	});

	let reqId = 0;
	let timer: ReturnType<typeof setTimeout> | null = null;
	let lastSig = '';
	let primed = false;

	function flushSearch() {
		if (timer) clearTimeout(timer);
		timer = null;
		void runSearch();
	}

	async function runSearch() {
		if (!queryReady) {
			syncLeads();
			return;
		}
		const filter = compileVulnQuery(query, sort.key, sort.dir, pageIndex * pageSize, pageSize);
		const sig = JSON.stringify({
			...filter,
			offset: 0,
			view,
			timelineWindow,
			timelineMode,
			timelineFlag
		});
		if (sig !== lastSig && pageIndex !== 0 && !pendingSelect) {
			lastSig = sig;
			pageIndex = 0;
			return;
		}
		lastSig = sig;
		const my = ++reqId;
		loading = true;
		try {
			if (timeline) {
				const res = await vulnerabilitiesApi.timeline(projectId, scanId, {
					...filter,
					window: timelineWindow,
					mode: timelineMode,
					flag: timelineFlag
				});
				if (my !== reqId) return;
				strips = res;
				items = res.items.map((i) => i.finding);
				issues = [];
				total = res.total;
				totalCapped = false;
				queryError = res.error;
				if (pendingVuln) {
					const id = pendingVuln;
					pendingVuln = null;
					const hit = items.find((v) => v.id === id);
					if (hit) open(hit);
					else void openById(id);
				}
				if (pendingSelect) {
					selected = pendingSelect === 'first' ? (items[0] ?? null) : (items.at(-1) ?? null);
					pendingSelect = null;
				}
			} else if (view === 'issues') {
				const res = await vulnerabilitiesApi.issues(projectId, scanId, filter);
				if (my !== reqId) return;
				issues = res.items;
				total = res.total;
				totalCapped = res.total_capped;
				queryError = res.error;
				if (expandedId && !issues.some((i) => i.template_id === expandedId)) collapse();
				else if (expandedId && instancesSig !== JSON.stringify(query))
					void loadInstances(expandedId, instanceLimit);
				if (pendingVuln) {
					const id = pendingVuln;
					pendingVuln = null;
					void openById(id);
				}
			} else {
				const res = await vulnerabilitiesApi.search(projectId, scanId, filter);
				if (my !== reqId) return;
				items = res.items;
				total = res.total;
				totalCapped = res.total_capped;
				queryError = res.error;
				if (pendingVuln) {
					const id = pendingVuln;
					pendingVuln = null;
					const hit = items.find((v) => v.id === id);
					if (hit) open(hit);
					else void openById(id);
				}
				if (pendingSelect) {
					selected = pendingSelect === 'first' ? (items[0] ?? null) : (items.at(-1) ?? null);
					pendingSelect = null;
				}
			}
			errored = false;
			if (!queryError && filter.q) queryBar?.remember(filter.q);
		} catch (e) {
			if (my === reqId) {
				items = [];
				issues = [];
				total = 0;
				totalCapped = false;
				errored = true;
				loadError = e instanceof Error ? e.message : null;
			}
		} finally {
			if (my === reqId) {
				loading = false;
				syncLeads();
			}
		}
	}

	let exportFilters = $derived(
		compileVulnQuery(query, sort.key, sort.dir, 0, 1) as unknown as Record<string, unknown>
	);
	let leadFilter = $derived(compileVulnQuery({ ...query, search: '' }, 'risk', -1, 0, 1));
	let leadSig = $derived(JSON.stringify(leadFilter));
	let leadFilterWithQuery = $derived({ ...leadFilter, q: query.search.trim() || null });
	let groupSig = $derived(groupBy ? JSON.stringify(leadFilterWithQuery) + groupBy : '');
	let loadedLeadSig = '';

	async function loadLeads() {
		const sig = leadSig;
		loadedLeadSig = sig;
		try {
			const res = await vulnerabilitiesApi.leads(projectId, scanId, leadFilter);
			if (leadSig === sig) leadSet = res.computed ? res : null;
		} catch {
			if (leadSig === sig) leadSet = null;
			loadedLeadSig = '';
		}
	}

	function syncLeads() {
		if (!active || loading || !ready) return;
		if (leadSig === loadedLeadSig) return;
		void loadLeads();
	}

	async function loadGroups() {
		if (!groupBy || !ready) {
			groupSet = null;
			return;
		}
		const my = ++groupReq;
		groupLoading = true;
		try {
			const res = await vulnerabilitiesApi.groups(projectId, scanId, groupBy, leadFilterWithQuery);
			if (my === groupReq) {
				groupSet = res;
				groupFailed = false;
			}
		} catch {
			if (my === groupReq) {
				groupSet = null;
				groupFailed = true;
			}
		} finally {
			if (my === groupReq) groupLoading = false;
		}
	}

	async function loadFacets() {
		if (!ready) return;
		try {
			facets = await vulnerabilitiesApi.facets(projectId, scanId);
			onScanTotal?.(facets.severity.reduce((n, f) => n + f.count, 0));
			facetsLoaded = true;
			facetsFailed = false;
		} catch {
			facetsFailed = true;
			if (!facetsLoaded) facets = EMPTY_VULN_FACETS;
		}
	}

	async function loadOverview() {
		if (!ready) return;
		try {
			overview = await vulnerabilitiesApi.overview(projectId, scanId);
			overviewFailed = false;
		} catch {
			overview = null;
			overviewFailed = true;
		}
	}

	async function loadInstances(templateId: string, limit: number) {
		const my = ++instanceReq;
		instancesSig = JSON.stringify(query);
		instancesLoading = true;
		try {
			const filter = compileVulnQuery({ ...query, templates: [templateId] }, 'host', 1, 0, limit);
			const res = await vulnerabilitiesApi.search(projectId, scanId, filter);
			if (my !== instanceReq) return;
			instances = res.items;
			instancesTotal = res.total;
		} catch {
			if (my === instanceReq) {
				instances = [];
				instancesTotal = 0;
			}
		} finally {
			if (my === instanceReq) instancesLoading = false;
		}
	}

	function collapse() {
		expandedId = null;
		instances = [];
		instancesTotal = 0;
		instanceLimit = INSTANCE_PAGE;
	}

	function toggleIssue(issue: IssueRead) {
		if (expandedId === issue.template_id) {
			collapse();
			return;
		}
		expandedId = issue.template_id;
		instances = [];
		instancesTotal = issue.findings;
		instanceLimit = INSTANCE_PAGE;
		void loadInstances(issue.template_id, instanceLimit);
	}

	function moreInstances() {
		if (!expandedId) return;
		instanceLimit += INSTANCE_PAGE;
		void loadInstances(expandedId, instanceLimit);
	}

	async function refresh(quiet = false) {
		refreshing = !quiet;
		try {
			if (!quiet) loadedLeadSig = '';
			forgetPeeks();
			tabCounts.refresh();
			leadSuggestions.refresh();
			await Promise.all([runSearch(), loadFacets(), loadGroups(), loadOverview()]);
			if (expandedId) await loadInstances(expandedId, instanceLimit);
		} finally {
			if (!quiet) refreshing = false;
		}
	}

	const liveRefresh = new LiveRefresh(() => refresh(true));
	$effect(() => {
		liveRefresh.notify(revision, active);
	});
	onDestroy(() => liveRefresh.stop());
	onDestroy(() => tabCounts.clear());

	$effect(() => {
		const filter = compileVulnQuery(tabQuery, 'severity', 1, 0, 1);
		const key = `${projectId}|${scanId}|${JSON.stringify(filter)}`;
		const filtered = tabFiltered && !isIssues && !timeline;
		if (!ready || !seen || !queryReady) return;
		untrack(() => {
			if (filtered) tabCounts.track(key, () => vulnerabilitiesApi.tabs(projectId, scanId, filter));
			else tabCounts.clear();
		});
	});

	$effect(() => {
		void JSON.stringify(query);
		void sort.key;
		void sort.dir;
		void pageIndex;
		void pageSize;
		void scanId;
		void projectId;
		void queryReady;
		void view;
		void timelineMode;
		void timelineWindow;
		void timelineFlag;
		if (!seen || !ready) return;
		if (timer) clearTimeout(timer);
		timer = setTimeout(runSearch, primed ? SEARCH_DEBOUNCE_MS : 0);
		primed = true;
		return () => {
			if (timer) clearTimeout(timer);
		};
	});

	$effect(() => {
		void scanId;
		void projectId;
		if (!seen) return;
		untrack(() => {
			void loadFacets();
			void loadOverview();
		});
	});

	$effect(() => {
		void scanId;
		void projectId;
		void revision;
		if (!onScanTotal || untrack(() => seen)) return;
		untrack(() => void loadFacets());
	});

	$effect(() => {
		void active;
		untrack(syncLeads);
	});

	$effect(() => {
		void groupSig;
		if (!groupBy) {
			groupSet = null;
			return;
		}
		return afterPause(loadGroups);
	});

	function syncUrl() {
		try {
			const sp = new SvelteURLSearchParams(location.search);
			const set = (k: string, v: string | null) => (v ? sp.set(k, v) : sp.delete(k));
			set('vuln_q', query.search || null);
			set('vuln_group', groupBy || null);
			set('vuln_view', view !== DEFAULT_VULN_VIEW ? view : null);
			set(
				'vuln_mode',
				timeline && timelineMode !== FindingTimelineMode.LIFESPANS ? timelineMode : null
			);
			set(
				'vuln_window',
				timeline && timelineWindow !== DEFAULT_TIMELINE_WINDOW ? String(timelineWindow) : null
			);
			set('vuln_flag', timeline ? timelineFlag : null);
			set('vuln_page', pageIndex > 0 ? String(pageIndex + 1) : null);
			set('vuln', drawerOpen && selected ? selected.id : null);
			set(
				'vuln_sort',
				sort.key !== DEFAULT_SORT.key || sort.dir !== DEFAULT_SORT.dir
					? `${sort.key}:${sort.dir === 1 ? 'asc' : 'desc'}`
					: null
			);
			urlSync.write(sp);
		} catch {
			// ignore
		}
	}
	const urlSync = new UrlSync([
		'vuln_q',
		'vuln_group',
		'vuln_view',
		'vuln_mode',
		'vuln_window',
		'vuln_flag'
	]);

	function restoreUrl(sp: URLSearchParams) {
		const search = sp.get('vuln_q') ?? '';
		if (search !== query.search) query = { ...query, search };
		const group = sp.get('vuln_group') ?? '';
		if (group !== groupBy) groupBy = group;
		const nextView = viewFrom(sp.get('vuln_view')) ?? DEFAULT_VULN_VIEW;
		if (nextView !== view) view = nextView;
		const nextMode = modeFrom(sp.get('vuln_mode'));
		if (nextView === TIMELINE && nextMode !== timelineMode) timelineMode = nextMode;
		const nextWindow = windowFrom(sp.get('vuln_window')) ?? DEFAULT_TIMELINE_WINDOW;
		if (nextView === TIMELINE && nextWindow !== timelineWindow) timelineWindow = nextWindow;
		const nextFlag = nextView === TIMELINE ? flagFrom(sp.get('vuln_flag'), nextMode) : null;
		if (nextFlag !== timelineFlag) timelineFlag = nextFlag;
		const [sortKey, sortDir] = sp.get('vuln_sort')?.split(':') ?? [];
		const nextSort = sortKey
			? { key: sortKey, dir: (sortDir === 'desc' ? -1 : 1) as 1 | -1 }
			: { ...DEFAULT_SORT };
		if (nextSort.key !== sort.key || nextSort.dir !== sort.dir) sort = nextSort;
		const nextPage = Math.max(0, Number(sp.get('vuln_page') ?? 1) - 1);
		if (nextPage !== pageIndex) pageIndex = nextPage;
		if (drawerOpen && !sp.get('vuln')) drawerOpen = false;
	}
	$effect(() => onPopSearch(restoreUrl));
	$effect(() => {
		void query.search;
		void groupBy;
		void pageIndex;
		void view;
		void timelineMode;
		void timelineWindow;
		void timelineFlag;
		void sort.key;
		void sort.dir;
		void drawerOpen;
		void selected?.id;
		if (!seen || !active) return;
		untrack(syncUrl);
	});

	function open(v: VulnerabilityRead) {
		selected = v;
		drawerOpen = true;
	}
	async function openById(id: string) {
		const owner = strips?.items.find((i) => i.finding.id === id)?.finding.scan_id ?? scanId;
		try {
			open(await vulnerabilitiesApi.detail(projectId, owner, id));
		} catch {
			toast.error('Finding not found');
		}
	}
	let lastAt = $state({ id: '', index: -1 });
	$effect(() => {
		if (selected && selectedIndex >= 0) lastAt = { id: selected.id, index: selectedIndex };
	});
	let held = $derived(selectedIndex < 0 && selected?.id === lastAt.id ? lastAt.index : -1);
	let sheetIndex = $derived(
		selectedIndex >= 0 ? selectedIndex : held >= 0 ? Math.min(held, sheetItems.length - 1) : -1
	);
	function step(dir: -1 | 1) {
		const next = held >= 0 ? (dir === 1 ? held : held - 1) : selectedIndex + dir;
		if (next >= 0 && next < sheetItems.length) {
			selected = sheetItems[next];
			return;
		}
		if (isIssues) return;
		if (dir === 1 && pageIndex < pageCount - 1) {
			pendingSelect = 'first';
			pageIndex += 1;
		} else if (dir === -1 && pageIndex > 0) {
			pendingSelect = 'last';
			pageIndex -= 1;
		}
	}
	function setView(next: VulnView) {
		if (next === view) return;
		view = next;
		checkedIds.clear();
		collapse();
		rowCursor.index = -1;
		pageIndex = 0;
		if (next === TIMELINE) {
			groupBy = '';
			sort = timelineSort(timelineMode);
		} else {
			timelineFlag = null;
			sort = { ...DEFAULT_SORT };
		}
	}
	function setTimelineMode(m: FindingTimelineMode) {
		if (m === timelineMode) return;
		timelineMode = m;
		timelineFlag = null;
		pageIndex = 0;
		rowCursor.index = -1;
		sort = timelineSort(m);
	}
	function setFlag(key: string) {
		timelineFlag = key === 'all' ? null : (key as FindingGroup | CheckFlag);
		pageIndex = 0;
	}
	function openScanTimeline(id: string) {
		void goto(
			ROUTES.results(VULN.tab, id, {
				vuln_view: TIMELINE,
				...(timelineMode !== FindingTimelineMode.LIFESPANS ? { vuln_mode: timelineMode } : {}),
				...(timelineWindow !== DEFAULT_TIMELINE_WINDOW
					? { vuln_window: String(timelineWindow) }
					: {})
			})
		);
	}
	function openPrevious() {
		const scans = strips?.scans ?? [];
		if (scans.length > 1) openScanTimeline(scans[scans.length - 2].id);
	}
	function openLifespan(item: FindingLifespan) {
		open(item.finding);
	}
	function showCheck(templateId: string) {
		setQuery({ ...query, templates: [templateId] });
		setView('findings');
	}
	function toggleSort(key: string) {
		sort = sort.key === key ? { key, dir: sort.dir === 1 ? -1 : 1 } : { key, dir: 1 };
		pageIndex = 0;
	}
	function toggleCheck(id: string) {
		if (checkedIds.has(id)) checkedIds.delete(id);
		else checkedIds.add(id);
	}
	function toggleSelectAll() {
		if (checkedCount === rowCount) checkedIds.clear();
		else if (isIssues) for (const i of issues) checkedIds.add(i.template_id);
		else for (const v of items) checkedIds.add(v.id);
	}
	function toggleCol(key: string) {
		findingPrefs.toggle(key as FindingColumn);
	}
	function toggleExpand(id: string) {
		if (expanded.has(id)) expanded.delete(id);
		else expanded.add(id);
	}
	let hideOptions = $derived.by(() => {
		if (isIssues) {
			const rows = issues.filter((i) => checkedIds.has(i.template_id));
			return [
				{
					label: hideLabel(
						rows.map((i) => i.template_name),
						lowerFirst(typePlural)
					),
					tokens: () => [...checkedIds].map((id) => excludeToken('template', id))
				}
			];
		}
		const rows = items.filter((v) => checkedIds.has(v.id));
		const names = [...new Set(rows.map((v) => v.template_name))];
		const hosts = [...new Set(rows.filter((v) => v.host).map((v) => v.host ?? ''))];
		return [
			{
				label: hideLabel(names, lowerFirst(typePlural)),
				tokens: () => [...new Set(rows.map((v) => excludeToken('template', v.template_id)))]
			},
			...(hosts.length
				? [
						{
							label: hideLabel(hosts, WEB.nounPlural),
							tokens: () => hosts.map((host) => excludeToken('host', host))
						}
					]
				: [])
		];
	});

	function setQuery(q: VulnQuery) {
		query = q;
		pageIndex = 0;
	}
	function toggleSeverity(sev: string) {
		setQuery({
			...query,
			severities: query.severities.includes(sev)
				? query.severities.filter((s) => s !== sev)
				: [...query.severities, sev]
		});
	}
	function toggleHost(host: string) {
		setQuery({
			...query,
			hosts: query.hosts.includes(host)
				? query.hosts.filter((h) => h !== host)
				: [...query.hosts, host]
		});
	}
	function setReviewTab(key: string) {
		if (key === 'active') setQuery({ ...query, states: [], includeSuppressed: false });
		else if (key === 'all') setQuery({ ...query, states: [], includeSuppressed: true });
		else
			setQuery({
				...query,
				states: [key],
				includeSuppressed: SUPPRESSED_STATES.includes(key)
			});
	}
	function drillGroup(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		groupBy = '';
	}
	function applyDsl(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		drawerOpen = false;
	}
	function showFindings(token: string) {
		setQuery({ ...query, search: appendToken(query.search, token) });
		setView('findings');
	}
	function showHost(filter: string) {
		drawerOpen = false;
		syncUrl();
		onTab?.(WEB.tab, filter);
	}
	function showLocation(matchedAt: string) {
		drawerOpen = false;
		setQuery({ ...emptyVulnQuery(), search: exactToken('location', matchedAt) });
		setView('findings');
	}

	function applyState(fingerprints: Set<string>, state: string, reason: string | null = null) {
		const patch = { state, reason, reason_at: null, reason_by: null };
		items = items.map((item) =>
			fingerprints.has(item.fingerprint) ? { ...item, ...patch } : item
		);
		instances = instances.map((item) =>
			fingerprints.has(item.fingerprint) ? { ...item, ...patch } : item
		);
		if (selected && fingerprints.has(selected.fingerprint)) {
			selected = { ...selected, ...patch };
		}
	}

	function afterTriage() {
		forgetPeeks();
		tabCounts.refresh();
		void loadFacets();
		void loadOverview();
		if (!query.includeSuppressed) {
			void runSearch();
			if (expandedId) void loadInstances(expandedId, instanceLimit);
		} else if (isIssues) {
			void runSearch();
		}
	}

	async function triage(v: VulnerabilityRead, state: string) {
		try {
			const result = await vulnerabilitiesApi.triage(
				projectId,
				v.scan_id ?? scanId,
				v.fingerprint,
				state
			);
			applyState(new Set([v.fingerprint]), result.state, result.reason);
			toast.success(`Finding marked ${VULN_STATE_LABELS[state].toLowerCase()}`, {
				description: result.updated > 1 ? `${result.updated} observations updated` : undefined
			});
			afterTriage();
		} catch {
			toast.error(`Finding not marked ${VULN_STATE_LABELS[state].toLowerCase()}`);
		}
	}

	async function triageMany(
		body: { fingerprints?: string[]; template_ids?: string[] },
		state: string,
		what: string
	) {
		bulkBusy = true;
		try {
			const result = await vulnerabilitiesApi.triageMany(projectId, scanId, { ...body, state });
			toast.success(`${what} marked ${VULN_STATE_LABELS[state].toLowerCase()}`, {
				description: `${formatCount(result.fingerprints)} ${
					result.fingerprints === 1 ? 'finding' : 'findings'
				} updated`
			});
			if (body.fingerprints) applyState(new Set(body.fingerprints), state);
			checkedIds.clear();
			afterTriage();
		} catch {
			toast.error(`${what} not marked ${VULN_STATE_LABELS[state].toLowerCase()}`);
		} finally {
			bulkBusy = false;
		}
	}

	function triageIssue(issue: IssueRead, state: string) {
		void triageMany({ template_ids: [issue.template_id] }, state, issue.template_name);
	}

	function triageChecked(state: string) {
		const what = `${checkedCount} ${checkedCount === 1 ? noun : nounPlural}`;
		if (isIssues) {
			void triageMany({ template_ids: [...checkedIds] }, state, what);
		} else {
			const fingerprints = items.filter((v) => checkedIds.has(v.id)).map((v) => v.fingerprint);
			void triageMany({ fingerprints }, state, what);
		}
	}

	const FILED_RECHECK_MS = 5000;
	let filedRecheck: ReturnType<typeof setTimeout> | null = null;
	onDestroy(() => {
		if (filedRecheck) clearTimeout(filedRecheck);
	});
	let fileFor = $state<{ fingerprints: string[]; templateIds: string[]; bulk: boolean } | null>(
		null
	);
	const showIssue = $derived(
		findingPrefs.shows('issue') && items.some((v) => (v.tickets ?? []).length > 0)
	);
	let fileOpen = $state(false);

	function fileOne(v: VulnerabilityRead) {
		fileFor = { fingerprints: [v.fingerprint], templateIds: [], bulk: false };
		fileOpen = true;
	}

	function fileChecked() {
		fileFor = isIssues
			? { fingerprints: [], templateIds: [...checkedIds], bulk: true }
			: {
					fingerprints: items.filter((v) => checkedIds.has(v.id)).map((v) => v.fingerprint),
					templateIds: [],
					bulk: true
				};
		fileOpen = true;
	}

	let proxies = $derived(connectorStore.items);
	let proxyCatalog = $derived(connectorStore.catalog);
	$effect(() => {
		const id = projectId;
		if (!id || !seen) return;
		untrack(() => {
			void connectorStore.load(id);
			void connectorStore.loadCatalog();
		});
	});
	async function sendChecked(connectorId: string, kind: ActionKind) {
		const ids = items
			.filter((v) => checkedIds.has(v.id))
			.map((v) => v.id)
			.slice(0, MAX_HANDOFF);
		const sent = await handoffToProxy({
			connectorId,
			projectId,
			scanId,
			body: { kind, finding_ids: ids },
			connectors: proxies,
			catalog: proxyCatalog
		});
		if (sent) checkedIds.clear();
		return sent;
	}

	function afterFiling() {
		if (fileFor?.bulk) checkedIds.clear();
		const reload = () => {
			void refresh(true);
			if (drawerOpen && selected) void openById(selected.id);
		};
		reload();
		if (filedRecheck) clearTimeout(filedRecheck);
		filedRecheck = setTimeout(reload, FILED_RECHECK_MS);
	}

	$effect(() => {
		if (drawerOpen && !isIssues) rowCursor.follow(selectedIndex);
	});
	const TRIAGE_KEYS: Record<string, string> = Object.fromEntries(
		Object.entries(VULN_STATE_KEYS).map(([state, key]) => [key, state])
	);

	function onKey(e: KeyboardEvent) {
		if (!active || e.metaKey || e.ctrlKey || e.altKey) return;
		if (keyTaken(e.target) || inPopover(e.target)) return;
		const top = topLayer();
		if (top && !(drawerOpen && top.getAttribute('data-slot') === 'sheet-content')) return;
		const nav = e.key === 'Enter' || e.key === 'ArrowRight' || e.key === 'ArrowLeft';
		if (nav && onControl(e.target, '[data-vuln-row-index]')) return;
		const cursor = rowCursor.index;
		const state = TRIAGE_KEYS[e.key];
		const target = drawerOpen ? selected : isIssues ? null : (items[cursor] ?? null);
		if (state && target && may(Feature.TRIAGE)) {
			e.preventDefault();
			void triage(target, state);
			return;
		}
		if (e.key === 'x' && !drawerOpen && !timeline) {
			e.preventDefault();
			const id = isIssues ? issues[cursor]?.template_id : items[cursor]?.id;
			if (id) toggleCheck(id);
			return;
		}
		if (e.key === '?' && !drawerOpen) {
			e.preventDefault();
			shortcutsOpen = true;
			return;
		}
		if (timeline && e.key === 'ArrowLeft' && !drawerOpen) {
			e.preventDefault();
			openPrevious();
			return;
		}
		if (drawerOpen || !rowCount) return;
		// the Esc that closed a sheet or dialog is not also a collapse
		if (e.key === 'Escape' && e.target instanceof Element && e.target.closest('[role=dialog]'))
			return;
		const row = !isIssues && !timeline ? items[cursor] : null;
		if (row && (e.key === 'e' || e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
			e.preventDefault();
			if (e.key === 'ArrowLeft') expanded.delete(row.id);
			else if (e.key === 'ArrowRight') expanded.add(row.id);
			else toggleExpand(row.id);
			return;
		}
		if (row && expanded.has(row.id) && /^[1-5]$/.test(e.key)) {
			e.preventDefault();
			findingBriefTabs.set(row.id, BRIEF_TABS[Number(e.key) - 1]);
			return;
		}
		if (e.key === 'Escape' && row && expanded.has(row.id)) {
			expanded.delete(row.id);
			return;
		}
		const handled = rowCursor.keys(e, rowCount, (i) => {
			if (isIssues && issues[i]) toggleIssue(issues[i]);
			else if (byCheck && strips?.checks[i]) showCheck(strips.checks[i].template_id);
			else if (!isIssues && items[i]) open(items[i]);
		});
		if (handled && e.key === 'Escape' && isIssues) collapse();
	}

	let rescanBusy = $state(false);

	$effect(() => {
		if (!active || !projectId) return;
		void rechecks.loadSchema();
		if (projectWide || !scanId) return;
		const id = scanId;
		untrack(() => rechecks.watch(id, projectId));
		return () => rechecks.unwatch(id);
	});

	$effect(() => {
		if (!active || !projectId || !projectWide) return;
		return rechecks.watchRescans(projectId);
	});

	function pickedRows() {
		const picked = items.filter((v) => checkedIds.has(v.id));
		if (picked.length) return picked;
		return items.filter((v) => v.id === selected?.id);
	}

	function picksOf(rows: typeof items): SeedPick[] {
		const picks: SeedPick[] = [];
		const seen: Record<string, true> = {};
		for (const v of rows) {
			const value = rescanSeed(v);
			if (!value) continue;
			const key = `${value}:${v.scan_id ?? ''}`;
			if (seen[key]) continue;
			seen[key] = true;
			picks.push({ value, scan_id: v.scan_id ?? scanId });
		}
		return picks;
	}

	function templatesOf(rows: typeof items): string[] {
		return [...new Set(rows.map((v) => v.template_id).filter(Boolean))] as string[];
	}

	function queryLabel(): string {
		return selectionLabel(
			query.search,
			chips.map((c) => c.label)
		);
	}

	function querySelection(q: VulnQuery = query): SeedSelection {
		const {
			limit: _l,
			offset: _o,
			sort: _s,
			order: _d,
			...filter
		} = compileVulnQuery(q, 'severity', 1, 0, 1);
		return {
			dimension: SurfaceDimension.VULNERABILITIES,
			query: { filter, scan_ids: scanId ? [scanId] : [] }
		};
	}

	function issueSelection(): SeedSelection {
		return querySelection({ ...query, templates: [...checkedIds] });
	}

	async function run(sel: SeedSelection, templates: string[]) {
		if (rescanBusy) return;
		if (templates.length > MAX_RUN_TEMPLATES) {
			toast.error(`Rescan limit · ${MAX_RUN_TEMPLATES} templates`);
			return;
		}
		rescanBusy = true;
		const ok = await startRescan(projectId, sel, { template_ids: templates });
		if (ok) checkedIds.clear();
		rescanBusy = false;
	}

	async function rescanSelection() {
		if (isIssues) {
			if (checkedIds.size) await run(issueSelection(), [...checkedIds]);
			return;
		}
		const rows = pickedRows();
		const picks = picksOf(rows);
		if (picks.length) {
			await run({ dimension: SurfaceDimension.VULNERABILITIES, picks }, templatesOf(rows));
		}
	}

	async function rescanOne(v: VulnerabilityRead) {
		const picks = picksOf([v]);
		if (picks.length)
			await run({ dimension: SurfaceDimension.VULNERABILITIES, picks }, [v.template_id]);
	}

	const SHORTCUTS: Shortcut[] = [
		['j / k', 'Move between findings'],
		['e / → / ←', 'Expand or collapse the row'],
		['1 to 5', 'Switch row tab'],
		['Enter', 'Open finding'],
		['x', 'Select finding'],
		[SEND_SHORTCUT, 'Send the open finding to Burp Suite'],
		[Object.values(VULN_STATE_KEYS).join(' / '), Object.values(VULN_STATE_LABELS).join(', ')],
		['/', 'Search'],
		['Esc', 'Collapse or clear']
	];

	async function rescanAllMatching() {
		await run(querySelection(), []);
	}

	let rescanOptionsFor = $state<{ selection: SeedSelection; templates: string[] } | null>(null);

	function openRescanOptions() {
		if (isIssues) {
			if (checkedIds.size)
				rescanOptionsFor = { selection: issueSelection(), templates: [...checkedIds] };
			return;
		}
		const rows = pickedRows();
		const picks = picksOf(rows);
		if (!picks.length) return;
		rescanOptionsFor = {
			selection: { dimension: SurfaceDimension.VULNERABILITIES, picks },
			templates: templatesOf(rows)
		};
	}

	function openRescanAllOptions() {
		rescanOptionsFor = { selection: querySelection(), templates: [] };
	}

	let barH = $state(0);
	let scrollRef = $state<HTMLElement | null>(null);

	let tableWidth = $state(0);
	let issueColumns = $derived(fitColumns(ISSUE_COLUMNS, tableWidth, ISSUE_LEAD_COLUMNS));
</script>

<svelte:window onkeydown={onKey} />

{#snippet sortHead(label: string, key: string, cls: string, align = '')}
	<div
		role="columnheader"
		class={cls}
		aria-sort={sort.key === key ? (sort.dir === -1 ? 'descending' : 'ascending') : undefined}
	>
		<button
			type="button"
			class="hit-24 flex w-full min-w-0 items-center gap-1 text-left tracking-wide uppercase hover:text-foreground {align} {sort.key ===
			key
				? 'text-foreground'
				: ''}"
			onclick={() => toggleSort(key)}
		>
			{label}
			{#if sort.key === key}
				{#if sort.dir === -1}<ArrowDown class="size-3" />{:else}<ArrowUp class="size-3" />{/if}
			{/if}
		</button>
	</div>
{/snippet}

<div class="mb-3">
	<FindingsStrip
		{overview}
		failed={overviewFailed}
		onRetry={() => void loadOverview()}
		total={!timeline || byCheck}
		counts={severityCounts}
		unit={isIssues ? typePlural : 'Findings'}
		severities={query.severities}
		newOn={query.newOnly}
		kevOn={query.kevOnly}
		provenOn={query.provenOnly}
		hostOn={(h) => query.hosts.includes(h)}
		onSeverity={toggleSeverity}
		onNew={() => setQuery({ ...query, newOnly: !query.newOnly })}
		onKev={() => setQuery({ ...query, kevOnly: !query.kevOnly })}
		onProven={() => setQuery({ ...query, provenOnly: !query.provenOnly })}
		onHost={toggleHost}
	/>
</div>

<div
	class="z-20 bg-background md:sticky md:top-[var(--scan-tabs-h,0px)] md:pt-2"
	bind:clientHeight={barH}
>
	<QueryBar
		bind:this={queryBar}
		{active}
		store={vulnQuerySchema}
		recentsKey={SURFACE[SurfaceDimension.VULNERABILITIES].recentsKey}
		hint="severity:critical and not is:cdn"
		value={query.search}
		facets={facetsAsRecord(facets) as unknown as Record<string, Facet[]>}
		busy={loading && !!query.search}
		{leadSet}
		total={errored ? null : total}
		capped={totalCapped}
		countNoun={noun}
		countNounPlural={nounPlural}
		serverError={queryError}
		onReady={(value) => (queryReady = value)}
		onChange={(v) => setQuery({ ...query, search: v })}
		onSubmit={flushSearch}
	/>
</div>

<Card.Root
	class="gap-0 overflow-clip rounded-t-none border-t-0 py-0"
	{@attach trackWidth((w) => (tableWidth = w))}
>
	<div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b pt-2 pr-3 pl-2 sm:pt-0">
		<div class="order-last min-w-0 grow basis-full sm:order-none sm:basis-0">
			{#if timeline}
				<CountTabs
					tabs={flagTabs}
					value={timelineFlag ?? 'all'}
					counts={flagCounts}
					onChange={setFlag}
				/>
			{:else}
				<CountTabs
					tabs={REVIEW_TABS}
					value={reviewTab}
					counts={reviewCounts}
					capped={tabFiltered && !isIssues ? tabCounts.capped : null}
					onChange={setReviewTab}
				/>
			{/if}
		</div>
		<ToggleGroup.Root
			type="single"
			value={view}
			onValueChange={(v) => v && setView(v as VulnView)}
			variant="outline"
			class="shrink-0"
			aria-label="View"
		>
			{#each views as option (option.key)}
				<ToggleGroup.Item value={option.key} class="px-2.5 text-xs font-normal">
					{option.key === 'issues' ? typePlural : option.label}
				</ToggleGroup.Item>
			{/each}
		</ToggleGroup.Root>
	</div>

	{#if overview}
		<CoverageStrip vulns={overview} {projectWide} />
	{:else if !overviewFailed}
		<div class="flex items-center border-b bg-muted/10 px-4 py-2" aria-hidden="true">
			<Skeleton class="h-4 w-72 max-w-full" />
		</div>
	{/if}

	<FilterToolbar
		facets={toolbarFacets}
		signals={toolbarSignals}
		extras={toolbarExtras}
		suggestions={leadSuggestions.list}
		onSuggest={leadSuggestions.apply}
		onClear={clearFilters}
	>
		{#snippet tools()}
			<ViewControls
				dimension={SurfaceDimension.VULNERABILITIES}
				dimensions={vulnQuerySchema.schema.group_dimensions}
				{groupBy}
				onGroupBy={(key) => (groupBy = key)}
				{sorts}
				sortKey={sort.key}
				sortDir={sort.dir}
				onSort={toggleSort}
				columns={isIssues ? ISSUE_COLUMNS : findingColumns}
				visible={isIssues ? ISSUE_COLUMNS.map((c) => c.key) : findingVisible}
				columnsLocked={isIssues || timeline}
				onToggleColumn={toggleCol}
				{density}
				onDensity={(d) => (density = d)}
				{refreshing}
				onRefresh={refresh}
				{projectId}
				{scanId}
				{exportFilters}
				showGroupBy={!timeline}
				onShortcuts={() => (shortcutsOpen = true)}
			/>
		{/snippet}
	</FilterToolbar>

	{#if timeline}
		<div class="flex flex-wrap items-center gap-x-4 gap-y-2 border-b px-3 py-2">
			<ToggleGroup.Root
				type="single"
				variant="outline"
				value={timelineMode}
				onValueChange={(v) => v && setTimelineMode(v as FindingTimelineMode)}
				aria-label="Rows"
			>
				{#each Object.values(FindingTimelineMode) as m (m)}
					<ToggleGroup.Item value={m} class="px-2.5 text-xs font-normal">
						{FINDING_MODE_LABELS[m]}
					</ToggleGroup.Item>
				{/each}
			</ToggleGroup.Root>
			<ScansWindow
				value={timelineWindow}
				onChange={(n) => {
					timelineWindow = n;
					pageIndex = 0;
				}}
			/>
		</div>
	{/if}

	{#if !groupBy && !timeline}
		<SelectionBar
			{noun}
			{nounPlural}
			{total}
			{totalCapped}
			maxAssets={rechecks.schema?.max_assets ?? 0}
			queryActive={Boolean(query.search.trim()) || chips.length > 0}
			query={queryLabel()}
			busy={rescanBusy}
			onRescanAll={rescanAllMatching}
			onRescanAllOptions={openRescanAllOptions}
		/>
	{/if}

	{#if loading && rowCount === 0 && !groupBy}
		<ScrollArea orientation="horizontal">
			<TableSkeleton
				lead={isIssues ? issueLead : VULN_LEAD_COLUMNS}
				columns={isIssues ? issueColumns : []}
				{density}
				selectable
			/>
		</ScrollArea>
	{:else if errored}
		<EmptyState
			bare
			icon={TriangleAlert}
			title="Findings not loaded"
			description={loadError ?? undefined}
		>
			<Button size="sm" variant="outline" onclick={() => refresh()}>Retry</Button>
		</EmptyState>
	{:else if groupBy}
		<GroupList
			set={groupSet}
			failed={groupFailed}
			onRetry={loadGroups}
			dimensions={vulnQuerySchema.schema.group_dimensions}
			noun={vulnQuerySchema.schema.noun}
			nounPlural={vulnQuerySchema.schema.noun_plural}
			loading={groupLoading}
			onPick={drillGroup}
		/>
	{:else if rowCount === 0}
		{#if queryError}
			<EmptyState bare icon={SearchX} title="Query did not run" description={queryError.message} />
		{:else if timeline && timelineFlag}
			<EmptyState bare icon={SearchX} title="No findings match" description={flagHelp}>
				<Button size="sm" variant="outline" onclick={() => setFlag('all')}>
					<X class="h-4 w-4" /> Clear filter
				</Button>
			</EmptyState>
		{:else if filtered}
			<EmptyState bare icon={SearchX} title="No findings match">
				<Button size="sm" variant="outline" onclick={() => setQuery(emptyVulnQuery())}>
					<X class="h-4 w-4" /> Clear filters
				</Button>
			</EmptyState>
		{:else if ranScan || (overview && projectWide)}
			<EmptyState bare icon={ShieldCheck} title="No findings" />
		{:else if overview}
			<EmptyState bare icon={ShieldCheck} title="Not scanned" />
		{:else}
			<EmptyState bare icon={TriangleAlert} title="Scan coverage not loaded">
				<Button size="sm" variant="outline" onclick={() => loadOverview()}>Retry</Button>
			</EmptyState>
		{/if}
	{:else if timeline && strips}
		{#if byCheck}
			<CheckMatrix
				{typeLabel}
				result={strips}
				{loading}
				focusedIndex={rowCursor.index}
				pad={rowPad}
				onOpen={showCheck}
				onOpenScan={openScanTimeline}
				track={rowCursor.track}
			/>
		{:else}
			<FindingTimeline
				result={strips}
				{loading}
				focusedIndex={rowCursor.index}
				selectedId={drawerOpen ? (selected?.id ?? null) : null}
				pad={rowPad}
				onOpen={openLifespan}
				onOpenScan={openScanTimeline}
				track={rowCursor.track}
			/>
		{/if}
	{:else if isIssues}
		<div role="table" aria-label={nounPlural}>
			<ListHeader
				sticky
				top={barH}
				follow={scrollRef}
				lead={issueLead}
				columns={issueColumns}
				{selectAllChecked}
				selectAllLabel={`Select all ${nounPlural} on this page`}
				onSelectAll={toggleSelectAll}
				sortKey={sort.key}
				sortDir={sort.dir}
				onSort={toggleSort}
			/>
			<ScrollArea orientation="horizontal" bind:ref={scrollRef}>
				<div
					class="divide-y divide-border/50 transition-opacity {loading ? 'opacity-60' : ''}"
					{@attach rowCursor.track}
				>
					{#each issues as issue, i (issue.template_id)}
						<div>
							<IssueRow
								{issue}
								index={i}
								{term}
								columns={issueColumns}
								checked={checkedIds.has(issue.template_id)}
								onCheck={toggleCheck}
								expanded={expandedId === issue.template_id}
								focused={rowCursor.index === i}
								pad={rowPad}
								onToggle={toggleIssue}
								onFilter={applyDsl}
								onFindings={showFindings}
								onHosts={showHost}
								onTriage={triageIssue}
							/>
							{#if expandedId === issue.template_id}
								<div role="row">
									<div role="cell">
										<IssueInstances
											items={instances}
											loading={instancesLoading}
											total={instancesTotal}
											pageSize={INSTANCE_PAGE}
											selectedId={drawerOpen ? (selected?.id ?? null) : null}
											onOpen={open}
											onMore={moreInstances}
										/>
									</div>
								</div>
							{/if}
						</div>
					{/each}
				</div>
			</ScrollArea>
		</div>
	{:else}
		<div class="@container/findings w-full" role="table" aria-label="Findings">
			<div
				class="z-10 bg-card md:sticky"
				style="top: calc(var(--scan-tabs-h, 0px) + {barH}px)"
				role="rowgroup"
			>
				<div
					class="flex items-center gap-3 border-b bg-muted/20 px-4 py-2 text-2xs font-medium tracking-wide text-muted-foreground uppercase"
					role="row"
				>
					<div class={FCOL.select} role="columnheader">
						<Checkbox
							checked={selectAllChecked === true}
							indeterminate={selectAllChecked === 'indeterminate'}
							onCheckedChange={toggleSelectAll}
							aria-label="Select all findings on this page"
						/>
					</div>
					{@render sortHead('Severity', 'severity', `${FCOL.severity} flex`)}
					{@render sortHead('Finding', 'name', `${FCOL.finding} flex`)}
					{#if projectWide}<div class={FCOL.target} role="columnheader">Target</div>{/if}
					{#if findingPrefs.shows('asset')}{@render sortHead(
							FINDING_COLUMN_LABELS.asset,
							'host',
							FCOL.asset
						)}{/if}
					{#if findingPrefs.shows('related')}<div class={FCOL.related} role="columnheader">
							{FINDING_COLUMN_LABELS.related}
						</div>{/if}
					{#if findingPrefs.shows('risk')}{@render sortHead(
							FINDING_COLUMN_LABELS.risk,
							'exploit',
							FCOL.risk
						)}{/if}
					{#if findingPrefs.shows('evidence')}<div class={FCOL.evidence} role="columnheader">
							{FINDING_COLUMN_LABELS.evidence}
						</div>{/if}
					{#if findingPrefs.shows('review')}<div class={FCOL.review} role="columnheader">
							{FINDING_COLUMN_LABELS.review}
						</div>{/if}
					{#if showIssue}<div class={FCOL.issue} role="columnheader">
							{FINDING_COLUMN_LABELS.issue}
						</div>{/if}
					{#if findingPrefs.shows('seen')}{@render sortHead(
							FINDING_COLUMN_LABELS.seen,
							'seen',
							FCOL.seen,
							'justify-end'
						)}{/if}
					<div class={FCOL.actions} role="columnheader"><span class="sr-only">Actions</span></div>
				</div>
			</div>
			<div
				class="transition-opacity {loading ? 'opacity-60' : ''}"
				role="rowgroup"
				{@attach rowCursor.track}
			>
				{#each items as v, i (v.id)}
					<FindingRow
						{v}
						index={i}
						{projectId}
						{scanId}
						{projectWide}
						{term}
						compact={density === 'compact'}
						expanded={expanded.has(v.id)}
						focused={rowCursor.index === i}
						selected={drawerOpen && selected?.id === v.id}
						checked={checkedIds.has(v.id)}
						onToggle={() => toggleExpand(v.id)}
						onCheck={() => toggleCheck(v.id)}
						onOpen={open}
						onFilter={applyDsl}
						onTab={(tab, filter) => {
							drawerOpen = false;
							syncUrl();
							onTab?.(tab, filter);
						}}
						onTriage={(item, state) => triage(item, state)}
						onRescan={rescanOne}
						onFileIssue={fileOne}
						{showIssue}
					/>
				{/each}
			</div>
		</div>
	{/if}

	{#if !errored && total > 0 && !groupBy}
		<ResultsPagination
			{total}
			capped={totalCapped}
			page={pageIndex}
			{pageSize}
			{noun}
			plural={nounPlural}
			onPage={(p) => (pageIndex = p)}
			onPageSize={(s) => {
				pageSize = s;
				pageIndex = 0;
			}}
		/>
	{/if}
</Card.Root>

<ShortcutsDialog bind:open={shortcutsOpen} shortcuts={SHORTCUTS} />

<VulnerabilityDetailSheet
	vuln={selected}
	{projectId}
	{scanId}
	open={drawerOpen}
	onOpenChange={(o) => (drawerOpen = o)}
	index={sheetIndex}
	pageOffset={isIssues ? 0 : pageIndex * pageSize}
	total={sheetTotal}
	capped={!isIssues && totalCapped}
	onStep={step}
	onCloseAutoFocus={rowCursor.restore}
	onFilter={applyDsl}
	onHost={showHost}
	onLocation={showLocation}
	onStructure={onTab
		? (u) => {
				const tokens = locationTokensFromUrl(u);
				if (tokens) {
					drawerOpen = false;
					onTab(EP.tab, tokens);
				}
			}
		: undefined}
	onTriage={triage}
	onTab={onTab
		? (tab, filter) => {
				drawerOpen = false;
				syncUrl();
				onTab(tab, filter);
			}
		: undefined}
	onOpenFinding={open}
	onRescan={rescanOne}
	onFileIssue={fileOne}
/>

{#if fileFor}
	<FileIssuesDialog
		bind:open={fileOpen}
		{projectId}
		{scanId}
		fingerprints={fileFor.fingerprints}
		templateIds={fileFor.templateIds}
		onFiled={afterFiling}
	/>
{/if}

<RowSelectionBar
	count={checkedCount}
	dimension={SurfaceDimension.VULNERABILITIES}
	{projectId}
	{scanId}
	{noun}
	{nounPlural}
	removes={isIssues ? 'findings' : undefined}
	copy={isIssues
		? [{ label: 'template IDs', values: () => [...checkedIds] }]
		: [
				{
					label: 'locations',
					values: () => items.filter((v) => checkedIds.has(v.id)).map((v) => v.matched_at)
				},
				{
					label: 'template IDs',
					values: () => [
						...new Set(items.filter((v) => checkedIds.has(v.id)).map((v) => v.template_id))
					]
				}
			]}
	hide={hideOptions}
	onHide={(tokens) => {
		setQuery({ ...query, search: appendTokens(query.search, tokens) });
		checkedIds.clear();
	}}
	ids={() => [...checkedIds]}
	deleteKey={isIssues ? 'template_id' : 'id'}
	exportIds={() => (isIssues ? [] : [...checkedIds])}
	exportFilters={isIssues ? { ...exportFilters, templates: [...checkedIds] } : exportFilters}
	onDeleted={() => {
		checkedIds.clear();
		void refresh();
	}}
	onClear={() => checkedIds.clear()}
>
	{#snippet actions()}
		{#if may(Feature.TRIAGE)}
			<DropdownMenu.Root>
				<DropdownMenu.Trigger>
					{#snippet child({ props })}
						<Button {...props} variant="ghost" size="sm" disabled={bulkBusy}>
							<Tags class="h-3.5 w-3.5 text-muted-foreground" />
							Mark as
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="center" class="w-48">
					{#each Object.entries(VULN_STATE_LABELS) as [value, label] (value)}
						<DropdownMenu.Item onclick={() => triageChecked(value)}>{label}</DropdownMenu.Item>
					{/each}
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		{/if}
		{#if may(Feature.ISSUES)}
			<Button variant="ghost" size="sm" onclick={fileChecked}>
				<SquareKanban class="h-3.5 w-3.5 text-muted-foreground" />
				File issues
			</Button>
		{/if}
		{#if !isIssues && proxies.length && may(Feature.BURP)}
			<ProxySend
				connectors={proxies}
				catalog={proxyCatalog}
				count={Math.min(checkedCount, MAX_HANDOFF)}
				variant="ghost"
				onSend={sendChecked}
			/>
		{/if}
		{#if may(Feature.SCANS)}
			<RescanAction
				count={checkedCount}
				dimension={SurfaceDimension.VULNERABILITIES}
				{noun}
				{nounPlural}
				busy={rescanBusy}
				onRescan={rescanSelection}
			/>
			<Button variant="ghost" size="sm" onclick={openRescanOptions}>
				<Settings2 class="h-3.5 w-3.5 text-muted-foreground" />
				Options
			</Button>
		{/if}
	{/snippet}
</RowSelectionBar>

<LaunchDialog
	open={rescanOptionsFor !== null}
	rescan={rescanOptionsFor
		? {
				selection: rescanOptionsFor.selection,
				dimension: SurfaceDimension.VULNERABILITIES,
				targetType,
				seedKind: seedKindFor(rechecks.schema, SurfaceDimension.VULNERABILITIES),
				assets: rescanOptionsFor.selection.picks?.map((pick) => pick.value) ?? [],
				queryLabel: rescanOptionsFor.selection.query ? queryLabel() : undefined,
				templateIds: rescanOptionsFor.templates
			}
		: null}
	onClose={() => {
		rescanOptionsFor = null;
		checkedIds.clear();
	}}
/>
