import { scanTagsApi } from '$lib/api/scan-tags';
import { scansApi } from '$lib/api/scans';
import type {
	ScanBatchCreate,
	ScanDaily,
	ScanRead,
	ScanStats,
	ScanStatus,
	ScanSortKey,
	ScanSortDir,
	ScanTargetTrend,
	ScanTimeRange
} from '$lib/types/scan';
import { SCAN_TIME_RANGES } from '$lib/types/scan';
import { WINDOWS } from '$lib/config/windows';
import { isLiveStatus, scanStatusTab } from '$lib/utilities/scan-status';
import { parseScanQuery, type ParsedScanQuery } from '$lib/utilities/scan-query';
import type { PaginatedResponse } from '$lib/types/pagination';
import { SvelteURLSearchParams } from 'svelte/reactivity';

export const HISTORY_WINDOW = WINDOWS['30d'];
export const HISTORY_DAYS = HISTORY_WINDOW.days;
const DAY_MS = 86_400_000;
const DEFAULT_SORT_KEY: ScanSortKey = 'started';
const DEFAULT_SORT_DIR: ScanSortDir = 'desc';
const DEFAULT_PAGE_SIZE = 25;

export interface ScanView {
	query?: string;
	statuses?: ScanStatus[];
	range?: ScanTimeRange;
	startedFrom?: string | null;
	startedTo?: string | null;
	latest?: boolean;
	sortKey?: ScanSortKey;
	sortDir?: ScanSortDir;
	page?: number;
	pageSize?: number;
}

function rangeFrom(range: ScanTimeRange): string | null {
	const n = SCAN_TIME_RANGES.find((r) => r.key === range)?.days;
	return n ? new Date(Date.now() - n * DAY_MS).toISOString() : null;
}

interface ScanFilters {
	projectId?: string;
	targetIds: string[];
	query: string;
	statuses: ScanStatus[];
	startedFrom: string | null;
	startedTo: string | null;
	latest: boolean;
	sortKey: ScanSortKey;
	sortDir: ScanSortDir;
}

interface PaginationState {
	currentPage: number;
	pageSize: number;
	totalItems: number;
	totalPages: number;
}

function defaultFilters(): ScanFilters {
	return {
		query: '',
		targetIds: [],
		statuses: [],
		startedFrom: null,
		startedTo: null,
		latest: false,
		sortKey: DEFAULT_SORT_KEY,
		sortDir: DEFAULT_SORT_DIR
	};
}

function createScansStore() {
	let scans = $state<ScanRead[]>([]);
	let stats = $state<ScanStats | null>(null);
	let daily = $state<ScanDaily | null>(null);
	let statsFailed = $state(false);
	let dailyFailed = $state(false);
	let trends = $state<Record<string, ScanTargetTrend>>({});

	let isLoading = $state(false);
	let refreshing = $state(false);
	let error = $state<string | null>(null);
	let loadError = $state<string | null>(null);
	let hasFetched = $state(false);

	let filters = $state<ScanFilters>(defaultFilters());
	let pagination = $state<PaginationState>({
		currentPage: 1,
		pageSize: DEFAULT_PAGE_SIZE,
		totalItems: 0,
		totalPages: 0
	});

	let loadSeq = 0;
	let queryDebounce: ReturnType<typeof setTimeout> | undefined;

	const parsed = $derived<ParsedScanQuery>(parseScanQuery(filters.query));

	const hasActiveFilters = $derived(
		filters.query.trim() !== '' ||
			filters.statuses.length > 0 ||
			filters.startedFrom !== null ||
			filters.startedTo !== null
	);

	const hasLive = $derived(scans.some((s) => isLiveStatus(s.status)));

	function filterParams() {
		const q = parsed;
		return {
			target_id: filters.targetIds,
			status: filters.statuses.length
				? filters.statuses
				: q.statuses.length
					? q.statuses
					: undefined,
			engine: q.engines.length ? q.engines : undefined,
			tag: q.tags.length ? q.tags : undefined,
			search: q.search || undefined,
			severity: q.severities.length ? q.severities : undefined,
			short: q.flags.partial ?? null,
			added: q.flags.added ?? null,
			started_from: filters.startedFrom,
			started_to: filters.startedTo,
			sort_by: filters.sortKey,
			sort_dir: filters.sortDir
		};
	}

	async function fetchAll(page: number | undefined, silent: boolean) {
		const projectId = filters.projectId;
		if (!projectId) return;
		if (parsed.error) {
			isLoading = false;
			return;
		}
		if (page !== undefined) pagination.currentPage = page;
		if (silent) refreshing = true;
		else isLoading = true;
		const seq = ++loadSeq;
		const size = pagination.pageSize;
		try {
			const res: PaginatedResponse<ScanRead> = await scansApi.list(projectId, {
				...filterParams(),
				latest: filters.latest && filters.targetIds.length === 0,
				page: pagination.currentPage,
				size
			});
			if (seq !== loadSeq) return;
			if (!res.items.length && res.pages > 0 && pagination.currentPage > res.pages) {
				fetchAll(res.pages, silent);
				return;
			}
			scans = res.items;
			pagination.totalItems = res.total;
			pagination.totalPages = res.pages;
			error = null;
			loadError = null;
			hasFetched = true;
			fetchTrends(projectId, res.items);
		} catch (e) {
			if (seq === loadSeq && !silent) {
				error = e instanceof Error ? e.message : 'Scans not loaded';
				loadError = error;
			}
		} finally {
			if (seq === loadSeq) {
				isLoading = false;
				refreshing = false;
			}
		}
	}

	function fetchTrends(projectId: string, rows: ScanRead[]) {
		const ids = [...new Set(rows.map((s) => s.target_id))];
		if (!ids.length) return;
		scansApi
			.trends(projectId, ids)
			.then((list) => {
				if (projectId !== filters.projectId) return;
				const next = { ...trends };
				for (const t of list) next[t.target_id] = t;
				trends = next;
			})
			.catch(() => {});
	}

	function fetchStats() {
		const projectId = filters.projectId;
		const targetIds = filters.targetIds;
		const current = () => projectId === filters.projectId && targetIds === filters.targetIds;
		if (!projectId) return;
		scansApi
			.stats(projectId, targetIds)
			.then((s) => {
				if (!current()) return;
				stats = s;
				statsFailed = false;
			})
			.catch(() => {
				if (current()) statsFailed = true;
			});
		scansApi
			.daily(projectId, HISTORY_DAYS, targetIds)
			.then((d) => {
				if (!current()) return;
				daily = d;
				dailyFailed = false;
			})
			.catch(() => {
				if (current()) dailyFailed = true;
			});
	}

	function reload() {
		pagination.currentPage = 1;
		fetchAll(1, false);
	}

	function toQueryString(): string {
		const sp = new SvelteURLSearchParams();
		for (const id of filters.targetIds) sp.append('target', id);
		if (filters.query.trim()) sp.set('q', filters.query.trim());
		const tab = scanStatusTab(filters.statuses);
		if (tab !== 'all') sp.set('status', tab);
		else for (const s of filters.statuses) sp.append('status', s);
		if (filters.latest) sp.set('view', 'latest');
		if (filters.startedFrom) sp.set('from', filters.startedFrom);
		if (filters.startedTo) sp.set('to', filters.startedTo);
		if (filters.sortKey !== DEFAULT_SORT_KEY) sp.set('sort', filters.sortKey);
		if (filters.sortDir !== DEFAULT_SORT_DIR) sp.set('dir', filters.sortDir);
		if (pagination.currentPage > 1) sp.set('page', String(pagination.currentPage));
		if (pagination.pageSize !== DEFAULT_PAGE_SIZE) sp.set('size', String(pagination.pageSize));
		return sp.toString();
	}

	function applyView(view: ScanView): boolean {
		const before = toQueryString();
		if (view.query !== undefined) filters.query = view.query;
		if (view.statuses !== undefined) filters.statuses = view.statuses;
		if (view.range !== undefined) {
			filters.startedFrom = rangeFrom(view.range);
			filters.startedTo = null;
		}
		if (view.startedFrom !== undefined) filters.startedFrom = view.startedFrom;
		if (view.startedTo !== undefined) filters.startedTo = view.startedTo;
		if (view.latest !== undefined) filters.latest = view.latest;
		if (view.sortKey) filters.sortKey = view.sortKey;
		if (view.sortDir) filters.sortDir = view.sortDir;
		if (view.pageSize) pagination.pageSize = view.pageSize;
		if (view.page) pagination.currentPage = view.page;
		else if (toQueryString() !== before) pagination.currentPage = 1;
		return toQueryString() !== before;
	}

	async function each(
		ids: string[],
		act: (id: string, projectId: string) => Promise<unknown>
	): Promise<{ ok: number; failed: number }> {
		const projectId = filters.projectId;
		if (!projectId) return { ok: 0, failed: ids.length };
		const results = await Promise.allSettled(ids.map((id) => act(id, projectId)));
		const ok = results.filter((r) => r.status === 'fulfilled').length;
		store.refresh();
		return { ok, failed: ids.length - ok };
	}

	function applyRow(updated: ScanRead) {
		const i = scans.findIndex((s) => s.id === updated.id);
		if (i !== -1) scans[i] = { ...scans[i], ...updated, findings: scans[i].findings };
	}

	const store = {
		get scans() {
			return scans;
		},
		get stats() {
			return stats;
		},
		/** The last stats request failed; `stats` may still hold an older answer. */
		get statsFailed() {
			return statsFailed;
		},
		get dailyFailed() {
			return dailyFailed;
		},
		get days() {
			return daily?.days ?? [];
		},
		get daily() {
			return daily;
		},
		get trends() {
			return trends;
		},
		get isLoading() {
			return isLoading;
		},
		get refreshing() {
			return refreshing;
		},
		get error() {
			return error;
		},
		get hasFetched() {
			return hasFetched;
		},
		/** Why the run list did not load; mutations report through `error`. */
		get loadError() {
			return loadError;
		},
		get filters() {
			return filters;
		},
		get parsed() {
			return parsed;
		},
		get pagination() {
			return pagination;
		},
		get hasActiveFilters() {
			return hasActiveFilters;
		},
		get hasLive() {
			return hasLive;
		},

		init(projectId: string, targetIds: string[] = [], view?: ScanView) {
			const scopeChanged =
				projectId !== filters.projectId || targetIds.join(',') !== filters.targetIds.join(',');
			if (scopeChanged) {
				filters = { ...defaultFilters(), projectId, targetIds };
				pagination.currentPage = 1;
				scans = [];
				stats = null;
				daily = null;
				statsFailed = false;
				dailyFailed = false;
				trends = {};
				hasFetched = false;
				loadError = null;
				if (view) applyView(view);
				fetchAll(undefined, false);
				fetchStats();
			} else {
				const stale = !hasFetched && !isLoading;
				if ((view && applyView(view)) || stale) fetchAll(undefined, false);
				if (stale) fetchStats();
			}
		},

		refresh() {
			fetchAll(pagination.currentPage, true);
			fetchStats();
		},

		/** Load again after a failure, showing the loading state. */
		retry() {
			fetchAll(pagination.currentPage, false);
			fetchStats();
		},

		markStale() {
			hasFetched = false;
		},

		setLatest(latest: boolean) {
			if (filters.latest === latest) return;
			filters.latest = latest;
			scans = [];
			reload();
		},

		loadTargetScans(targetId: string, exclude: string, size = 50): Promise<ScanRead[]> {
			const projectId = filters.projectId;
			if (!projectId) return Promise.resolve([]);
			return scansApi
				.list(projectId, { target_id: targetId, size, sort_by: 'started', sort_dir: 'desc' })
				.then((r) => r.items.filter((s) => s.id !== exclude));
		},

		setQuery(q: string, immediate = false) {
			filters.query = q;
			if (queryDebounce) clearTimeout(queryDebounce);
			if (parseScanQuery(q).error) return;
			if (immediate) reload();
			else queryDebounce = setTimeout(() => reload(), 300);
		},

		setStatuses(statuses: ScanStatus[]) {
			filters.statuses = statuses;
			reload();
		},

		setRange(from: string | null, to: string | null) {
			filters.startedFrom = from;
			filters.startedTo = to;
			reload();
		},

		toQueryString,

		setSort(key: ScanSortKey, dir?: ScanSortDir) {
			if (dir) {
				filters.sortKey = key;
				filters.sortDir = dir;
			} else if (filters.sortKey === key) {
				filters.sortDir = filters.sortDir === 'asc' ? 'desc' : 'asc';
			} else {
				filters.sortKey = key;
				filters.sortDir = 'desc';
			}
			reload();
		},

		clearFilters() {
			filters.query = '';
			filters.statuses = [];
			filters.startedFrom = null;
			filters.startedTo = null;
			reload();
		},

		setPage(page: number) {
			fetchAll(page, false);
		},

		setPageSize(size: number) {
			pagination.pageSize = size;
			pagination.currentPage = 1;
			fetchAll(1, false);
		},

		async cancel(scan: ScanRead): Promise<boolean> {
			const projectId = filters.projectId;
			if (!projectId) return false;
			try {
				applyRow(await scansApi.cancel(scan.id, projectId));
				store.refresh();
				return true;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Scan not cancelled';
				return false;
			}
		},

		async pause(scan: ScanRead): Promise<ScanRead | null> {
			const projectId = filters.projectId;
			if (!projectId) return null;
			try {
				const updated = await scansApi.pause(scan.id, projectId);
				applyRow(updated);
				store.refresh();
				return updated;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Scan not paused';
				return null;
			}
		},

		async resume(scan: ScanRead): Promise<ScanRead | null> {
			const projectId = filters.projectId;
			if (!projectId) return null;
			try {
				const updated = await scansApi.resume(scan.id, projectId);
				applyRow(updated);
				store.refresh();
				return updated;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Scan not resumed';
				return null;
			}
		},

		async remove(scan: ScanRead): Promise<boolean> {
			const projectId = filters.projectId;
			if (!projectId) return false;
			try {
				await scansApi.remove(scan.id, projectId);
				scans = scans.filter((s) => s.id !== scan.id);
				store.refresh();
				return true;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Scan not deleted';
				return false;
			}
		},

		async tagMany(ids: string[], add: string[], remove: string[]): Promise<boolean> {
			const projectId = filters.projectId;
			if (!projectId || !ids.length) return false;
			try {
				const result = await scanTagsApi.assign(projectId, ids, add, remove);
				for (const a of result) {
					const i = scans.findIndex((s) => s.id === a.scan_id);
					if (i !== -1) scans[i] = { ...scans[i], tags: a.tags };
				}
				fetchStats();
				return true;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Tags not saved';
				return false;
			}
		},

		removeMany(ids: string[]) {
			return each(ids, (id, pid) => scansApi.remove(id, pid));
		},

		cancelMany(ids: string[]) {
			return each(ids, (id, pid) => scansApi.cancel(id, pid));
		},

		async cancelAll(): Promise<number | null> {
			const projectId = filters.projectId;
			if (!projectId) return null;
			error = null;
			try {
				const { cancelled } = await scansApi.cancelAll(projectId, filters.targetIds);
				store.refresh();
				return cancelled;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Scans not cancelled';
				return null;
			}
		},

		async launchScans(projectId: string, body: ScanBatchCreate): Promise<ScanRead[] | null> {
			error = null;
			try {
				const created = await scansApi.launchBatch(projectId, body);
				if (projectId === filters.projectId) store.refresh();
				return created;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Scans not started';
				return null;
			}
		},

		clear() {
			loadSeq++;
			scans = [];
			stats = null;
			daily = null;
			trends = {};
			filters = defaultFilters();
			pagination = { currentPage: 1, pageSize: DEFAULT_PAGE_SIZE, totalItems: 0, totalPages: 0 };
			error = null;
			loadError = null;
			statsFailed = false;
			dailyFailed = false;
			hasFetched = false;
		}
	};
	return store;
}

export const scansStore = createScansStore();
