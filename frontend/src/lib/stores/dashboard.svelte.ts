import { dashboardApi } from '$lib/api/dashboard';
import { ipsApi } from '$lib/api/scan-results';
import type { IpFacetSet } from '$lib/utilities/ip-groups';
import { SvelteSet } from 'svelte/reactivity';
import { isScoped, sameTargetScope, type TargetScope } from '$lib/utilities/surface-scope';

import {
	DASHBOARD_SLICES,
	DEFAULT_DASHBOARD_WINDOW,
	type DashboardSlice,
	type DashboardDiscovery,
	type DashboardOverview,
	type DashboardReadiness,
	type DashboardSurfaceRisk,
	type DashboardWindow,
	type DashboardWindowCounts
} from '$lib/types/dashboard';

const REFRESH_ON_RETURN_MS = 60_000;

function createDashboardStore() {
	let projectId = $state<string | undefined>(undefined);
	let overview = $state<DashboardOverview | null>(null);
	let discovery = $state<DashboardDiscovery | null>(null);
	let readiness = $state<DashboardReadiness | null>(null);
	let readinessFailed = $state(false);
	let ipFacets = $state<IpFacetSet | null>(null);
	let surfaceRisk = $state<DashboardSurfaceRisk | null>(null);
	let windowCounts = $state<DashboardWindowCounts | null>(null);
	let windowLoading = $state(false);
	let extrasLoading = $state(false);
	let changeWindow = $state<DashboardWindow>(DEFAULT_DASHBOARD_WINDOW);
	let scope = $state<TargetScope>({});
	let loading = $state(false);
	let error = $state<string | null>(null);
	let fetchedAt = $state(0);
	let revision = $state(0);
	const failed = new SvelteSet<DashboardSlice>();
	let seq = 0;

	async function load() {
		const pid = projectId;
		const win = changeWindow;
		const sc = $state.snapshot(scope);
		if (!pid) return;
		const mySeq = ++seq;
		loading = true;
		extrasLoading = true;
		const requestedAt = Date.now();
		const pending = dashboardApi.overview(pid, win, sc);
		// Defer secondary requests until a fresh project has results.
		const mature = isScoped(sc) || !!overview?.runs_completed;
		const loadSecondary = () => {
			void loadWindow(pid, win, sc, mySeq);
			void loadDiscovery(pid, mySeq);
		};
		if (mature) loadSecondary();
		try {
			const data = await pending;
			if (mySeq !== seq) return;
			overview = data;
			error = null;
			fetchedAt = requestedAt;
		} catch (e) {
			if (mySeq !== seq) return;
			error = e instanceof Error ? e.message : 'Dashboard not loaded';
			if (overview && overview.window !== win) {
				changeWindow = overview.window;
				void loadWindow(pid, changeWindow, sc, ++seq);
				loading = extrasLoading = false;
				return;
			}
		}
		if (mySeq !== seq) return;
		if (!overview || (!isScoped(sc) && !overview.runs_completed)) {
			extrasLoading = false;
			if (overview) await loadReadiness(mySeq);
			if (mySeq === seq) loading = false;
			return;
		}
		loading = false;
		if (!mature) loadSecondary();
		void loadExtras(pid, sc, mySeq);
	}

	async function loadReadiness(mySeq: number) {
		readinessFailed = false;
		try {
			const data = await dashboardApi.readiness();
			if (mySeq === seq) readiness = data;
		} catch {
			if (mySeq !== seq) return;
			readiness = null;
			readinessFailed = true;
		}
	}

	async function loadWindow(pid: string, win: DashboardWindow, sc: TargetScope, mySeq: number) {
		windowLoading = true;
		try {
			const data = await dashboardApi.window(pid, win, sc);
			if (mySeq !== seq) return;
			windowCounts = data;
			failed.delete('window');
		} catch {
			if (mySeq !== seq) return;
			windowCounts = null;
			failed.add('window');
		} finally {
			if (mySeq === seq) windowLoading = false;
		}
	}

	async function loadDiscovery(pid: string, mySeq: number) {
		try {
			const data = await dashboardApi.discovery(pid);
			if (mySeq !== seq) return;
			discovery = data;
			failed.delete('discovery');
		} catch {
			if (mySeq !== seq) return;
			discovery = null;
			failed.add('discovery');
		}
	}

	async function loadExtras(pid: string, sc: TargetScope, mySeq: number) {
		extrasLoading = true;
		const keep = () => mySeq === seq;
		const settle = async <T>(
			slice: DashboardSlice,
			work: Promise<T>,
			apply: (value: T | null) => void
		) => {
			try {
				const value = await work;
				if (!keep()) return;
				apply(value);
				failed.delete(slice);
			} catch {
				if (!keep()) return;
				apply(null);
				failed.add(slice);
			}
		};
		await Promise.all([
			settle('surfaceRisk', dashboardApi.surfaceRisk(pid, sc), (v) => (surfaceRisk = v)),
			settle('ipFacets', ipsApi.facets(pid, '', sc), (v) => (ipFacets = v))
		]);
		if (keep()) extrasLoading = false;
	}

	function resetData() {
		overview = null;
		discovery = null;
		readiness = null;
		readinessFailed = false;
		ipFacets = null;
		surfaceRisk = null;
		windowCounts = null;
		windowLoading = false;
		extrasLoading = false;
		error = null;
		fetchedAt = 0;
		failed.clear();
	}

	return {
		get revision() {
			return revision;
		},
		get fetchedAt() {
			return fetchedAt;
		},
		get overview() {
			return overview;
		},
		get discovery() {
			return discovery;
		},
		get readiness() {
			return readiness;
		},
		get readinessFailed() {
			return readinessFailed;
		},

		get ipFacets() {
			return ipFacets;
		},
		get surfaceRisk() {
			return surfaceRisk;
		},
		get windowCounts() {
			return windowCounts;
		},
		get windowLoading() {
			return windowLoading;
		},
		get extrasLoading() {
			return extrasLoading;
		},
		get window() {
			return changeWindow;
		},
		get scope(): TargetScope {
			return scope;
		},
		get loading() {
			return loading;
		},
		get error() {
			return error;
		},
		get failedSlices(): DashboardSlice[] {
			return DASHBOARD_SLICES.filter((slice) => failed.has(slice));
		},

		init(pid: string, next: TargetScope = {}) {
			if (pid === projectId) {
				if (!sameTargetScope(scope, next)) {
					resetData();
					scope = next;
					void load();
				} else if (
					!loading &&
					(!fetchedAt ||
						!overview?.runs_completed ||
						Date.now() - fetchedAt >= REFRESH_ON_RETURN_MS ||
						error)
				)
					void load();
				return;
			}
			projectId = pid;
			scope = next;
			resetData();
			void load();
		},

		refresh() {
			if (!loading) void load();
		},

		markStale() {
			// Invalidate the in-flight snapshot too if inventory changes during a refresh.
			seq++;
			loading = false;
			fetchedAt = 0;
			revision++;
		},

		setWindow(win: DashboardWindow) {
			if (win === changeWindow) return;
			changeWindow = win;
			void load();
		},

		clear() {
			seq++;
			projectId = undefined;
			resetData();
			changeWindow = DEFAULT_DASHBOARD_WINDOW;
			scope = {};
			loading = false;
		}
	};
}

export const dashboardStore = createDashboardStore();
