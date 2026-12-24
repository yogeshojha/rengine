import { SvelteSet } from 'svelte/reactivity';
import { untrack } from 'svelte';
import { toast } from 'svelte-sonner';
import { dashboardApi } from '$lib/api/dashboard';
import { auth } from '$lib/stores/auth.svelte';
import { STORAGE_KEYS } from '$lib/config/storage-keys';
import type {
	DashboardFinding,
	DashboardRisk,
	ReviewAction,
	ReviewEvent
} from '$lib/types/dashboard';
import { useScopedRoutes } from '../scope-links';
import { currentReview, needsReview } from './report';

const signature = (f: DashboardFinding) =>
	[f.id, f.finding_count, f.host_count, f.latest_at].join(':');

export function useQueue(project: () => string, risk: () => DashboardRisk) {
	const routes = useScopedRoutes();
	const key = $derived(
		auth.user ? [STORAGE_KEYS.dashboardReviewed, auth.user.id, project()].join(':') : null
	);
	let personal = $state(false);
	let tab = $state<'pending' | 'mine' | 'reviewed'>('pending');
	let checked = $state<string[]>([]);
	let extra = $state.raw<DashboardFinding[]>([]);
	let events = $state.raw<Record<string, ReviewEvent>>({});
	let loading = $state(false);
	let moreBusy = $state(false);
	let saving = $state(false);
	let failed = $state(false);
	let request = 0;
	let generation = 0;
	const groups = $derived([...risk().queue, ...extra].filter(needsReview));
	const marked = (f: DashboardFinding) =>
		personal ? checked.includes(signature(f)) : currentReview(f, events[f.id]);
	const pending = $derived(groups.filter((f) => !marked(f)));
	const mine = $derived(pending.filter((f) => events[f.id]?.owner_id === auth.user?.id));
	const rows = $derived(
		tab === 'reviewed' ? groups.filter(marked) : tab === 'mine' ? mine : pending
	);
	const remaining = $derived(Math.max(0, risk().review_groups - groups.length));

	$effect(() => {
		checked = [];
		if (!key) return;
		try {
			const stored = JSON.parse(localStorage.getItem(key) ?? '[]');
			if (Array.isArray(stored)) checked = stored.filter((id) => typeof id === 'string');
		} catch {
			/* Private browsing may block storage. */
		}
	});
	$effect(() => {
		void risk().queue;
		void project();
		generation++;
		extra = [];
		events = {};
		moreBusy = false;
		saving = false;
		return () => {
			generation++;
			request++;
		};
	});
	$effect(() => {
		if (personal) return;
		void groups;
		untrack(() => void refresh());
		const check = () => {
			if (!document.hidden && !saving && !moreBusy) void refresh();
		};
		const timer = setInterval(check, 30000);
		window.addEventListener('focus', check);
		return () => {
			clearInterval(timer);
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
			const entries: ReviewEvent[] = [];
			for (let i = 0; i < list.length; i += 40) {
				entries.push(
					...(await dashboardApi.reviews(
						pid,
						list.slice(i, i + 40).map((f) => f.id)
					))
				);
				if (id !== request) return;
			}
			events = Object.fromEntries(entries.map((e) => [e.finding_id, e]));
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
	async function change(f: DashboardFinding, action: ReviewAction) {
		if (saving || failed || loading) return false;
		const current = generation;
		saving = true;
		try {
			const result = await dashboardApi.changeReview(
				project(),
				f,
				action,
				events[f.id]?.id ?? null
			);
			if (current !== generation) return false;
			events = { ...events, [f.id]: result };
			return true;
		} catch (e) {
			if (current === generation) {
				toast.error(e instanceof Error ? e.message : 'Could not update the review.');
				await refresh();
			}
			return false;
		} finally {
			if (current === generation) saving = false;
		}
	}
	function markPrivate(f: DashboardFinding) {
		const id = signature(f);
		checked = marked(f) ? checked.filter((x) => x !== id) : [...checked, id].slice(-1000);
		if (key)
			try {
				localStorage.setItem(key, JSON.stringify(checked));
			} catch {
				toast.warning('Saved for this session only');
			}
	}
	function setPersonal(value: boolean) {
		personal = value;
		tab = 'pending';
	}
	return {
		get personal() {
			return personal;
		},
		setPersonal,
		get tab() {
			return tab;
		},
		set tab(value) {
			tab = value;
		},
		get events() {
			return events;
		},
		get rows() {
			return rows;
		},
		get remaining() {
			return remaining;
		},
		get mine() {
			return personal ? 0 : mine.length;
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
		change,
		marked,
		markPrivate,
		refresh
	};
}
