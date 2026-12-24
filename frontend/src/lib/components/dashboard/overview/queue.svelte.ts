import { SvelteSet } from 'svelte/reactivity';
import { untrack } from 'svelte';
import { toast } from 'svelte-sonner';
import { dashboardApi } from '$lib/api/dashboard';
import { auth } from '$lib/stores/auth.svelte';
import type { DashboardFinding, DashboardRisk, ReviewMark } from '$lib/types/dashboard';
import { useScopedRoutes } from '../scope-links';
import { currentReview, needsReview } from './report';

export function useQueue(project: () => string, risk: () => DashboardRisk) {
	const routes = useScopedRoutes();
	let tab = $state<'pending' | 'reviewed'>('pending');
	let extra = $state.raw<DashboardFinding[]>([]);
	let marks = $state.raw<Record<string, ReviewMark> | null>(null);
	let loading = $state(false);
	let moreBusy = $state(false);
	let saving = $state(false);
	let failed = $state(false);
	let request = 0;
	let generation = 0;
	const groups = $derived([...risk().queue, ...extra].filter(needsReview));
	const marked = (f: DashboardFinding) => currentReview(f, marks?.[f.id]);
	const pending = $derived(groups.filter((f) => !marked(f)));
	const rows = $derived(tab === 'reviewed' ? groups.filter(marked) : pending);
	const remaining = $derived(Math.max(0, risk().review_groups - groups.length));

	$effect(() => {
		void risk().queue;
		void project();
		void auth.user?.id;
		generation++;
		extra = [];
		marks = null;
		moreBusy = false;
		saving = false;
		return () => {
			generation++;
			request++;
		};
	});
	$effect(() => {
		void groups;
		untrack(() => void refresh());
		const check = () => {
			if (!document.hidden && !saving && !moreBusy) void refresh();
		};

		window.addEventListener('focus', check);
		return () => {
			window.removeEventListener('focus', check);
			request++;
		};
	});

	async function refresh() {
		const id = ++request;
		const list = groups;
		const pid = project();
		loading = true;
		try {
			const entries: ReviewMark[] = [];
			for (let i = 0; i < list.length; i += 40) {
				entries.push(
					...(await dashboardApi.reviews(
						pid,
						list.slice(i, i + 40).map((f) => f.id)
					))
				);
				if (id !== request) return;
			}
			marks = Object.fromEntries(entries.map((e) => [e.finding_id, e]));
			failed = false;
		} catch {
			if (id === request) failed = true;
		} finally {
			if (id === request) loading = false;
		}
	}
	async function more() {
		if (moreBusy || !remaining) return;
		const current = generation;
		moreBusy = true;
		try {
			const page = await dashboardApi.queue(project(), routes.scope, groups.length);
			if (current !== generation) return;
			const ids = new SvelteSet(groups.map((f) => f.id));
			const next = page.queue.filter(needsReview);
			if (
				!next.length ||
				next.some((f) => ids.has(f.id)) ||
				page.review_groups !== risk().review_groups
			) {
				toast.error('The queue changed. Refresh the dashboard to continue.');
				return;
			}
			extra = [...extra, ...next];
		} catch {
			toast.error('Could not load more groups. Try again.');
		} finally {
			if (current === generation) moreBusy = false;
		}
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
			if (current === generation) saving = false;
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
				onClick: () => {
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
		more,
		toggle,
		refresh
	};
}
