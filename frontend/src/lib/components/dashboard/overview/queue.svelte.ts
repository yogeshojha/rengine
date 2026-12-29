import { untrack } from 'svelte';
import { toast } from 'svelte-sonner';
import { dashboardApi } from '$lib/api/dashboard';
import { auth } from '$lib/stores/auth.svelte';
import type { DashboardFinding, DashboardRisk, ReviewMark } from '$lib/types/dashboard';
import { useScopedRoutes } from '../scope-links';
import { currentReview } from './report';
import { visitKey } from '$lib/utilities/dashboard-summary';
import { loadQueuePages } from './queue-pages';

export function useQueue(project: () => string, risk: () => DashboardRisk) {
	const routes = useScopedRoutes();
	let tab = $state<'pending' | 'reviewed'>('pending');
	let groups = $state.raw<DashboardFinding[]>([]);
	let marks = $state.raw<Record<string, ReviewMark> | null>(null);
	let loading = $state(false);
	let moreBusy = $state(false);
	let saving = $state(false);
	let failed = $state(false);
	let pageError = $state<'offline' | 'changed' | null>(null);
	let request = 0;
	let generation = 0;
	let deferred = false;
	let task = Promise.resolve();
	const identity = $derived(visitKey(auth.user?.id ?? '', project(), routes.scope));
	const marked = (f: DashboardFinding) => currentReview(f, marks?.[f.id]);
	const pending = $derived(groups.filter((f) => !marked(f)));
	const rows = $derived(failed ? groups : tab === 'reviewed' ? groups.filter(marked) : pending);
	const remaining = $derived(Math.max(0, risk().review_groups - groups.length));

	$effect(() => {
		void identity;
		generation++;
		groups = [];
		marks = null;
		tab = 'pending';
		failed = saving = deferred = false;
		pageError = null;
		const check = () => {
			if (!document.hidden && !saving && !loading && !moreBusy) void refresh();
		};
		window.addEventListener('focus', check);
		return () => {
			window.removeEventListener('focus', check);
			generation++;
			request++;
		};
	});
	$effect(() => {
		void risk();
		void identity;
		untrack(() => {
			if (saving) deferred = true;
			else void refresh();
		});
	});

	async function load(depth: number, append = false) {
		const id = ++request;
		loading = !append;
		moreBusy = append;
		const result = await loadQueuePages({
			project: project(),
			scope: routes.scope,
			risk: risk(),
			depth,
			current: () => id === request,
			append: append && marks ? { groups, marks } : undefined
		});
		if (!result || id !== request) return;
		loading = moreBusy = false;
		pageError = result.pageError;
		failed = !result.marks;
		// Never replace a deep investigation with a partial refresh on a network error.
		if ((failed || pageError) && groups.length > result.groups.length) return;
		groups = result.groups;
		marks = result.marks;
	}

	function refresh() {
		return (task = load(groups.length + (pageError === 'offline' ? 1 : 0)));
	}
	function more() {
		if (loading || saving || moreBusy || failed || !remaining) return task;
		return (task = load(groups.length + 1, true));
	}
	async function restore(depth: number) {
		const current = generation;
		do {
			await task;
			if (current !== generation || failed || pageError) return;
			if (!loading && !moreBusy && groups.length < depth && remaining) task = load(depth, true);
		} while (loading || moreBusy);
	}

	async function change(f: DashboardFinding, reviewed: boolean) {
		if (saving || failed || loading || moreBusy || !marks) return false;
		const current = generation;
		saving = true;
		try {
			const result = await dashboardApi.changeReview(
				project(),
				f,
				reviewed,
				marks[f.id]?.id ?? null
			);
			if (current !== generation) return false;
			const updated = { ...marks };
			if (result) updated[f.id] = result;
			else delete updated[f.id];
			marks = updated;
			return true;
		} catch (e) {
			if (current === generation) {
				toast.error(e instanceof Error ? e.message : 'Could not save your review.');
				await refresh();
			}
			return false;
		} finally {
			if (current === generation) {
				saving = false;
				if (deferred) {
					deferred = false;
					void refresh();
				} else if (!pending.length && remaining && !pageError) void more();
			}
		}
	}

	async function toggle(f: DashboardFinding) {
		const previous = marked(f);
		if (!(await change(f, !previous))) return false;
		const current = generation;
		const version = marks?.[f.id]?.id;
		toast.success(previous ? 'Moved to pending' : 'Marked reviewed', {
			action: {
				label: 'Undo',
				onClick: async () => {
					await task;
					if (generation !== current || marks?.[f.id]?.id !== version) return;
					void change(f, previous);
				}
			}
		});
		return true;
	}

	return {
		get ready() {
			return marks !== null;
		},
		get pageError() {
			return pageError;
		},
		get tab() {
			return tab;
		},
		set tab(value) {
			tab = value;
		},
		get rows() {
			return rows;
		},
		get remaining() {
			return remaining;
		},
		get pending() {
			return pending.length;
		},
		get total() {
			return groups.length;
		},
		get busy() {
			return saving || loading;
		},
		get failed() {
			return failed;
		},
		get moreBusy() {
			return moreBusy;
		},
		restore,
		more,
		toggle,
		refresh
	};
}
