import { toast } from 'svelte-sonner';
import { auth } from '$lib/stores/auth.svelte';
import type { DashboardOverview } from '$lib/types/dashboard';
import { untrack } from 'svelte';
import { nextBriefing, storyId, topics, type Topic } from '$lib/utilities/briefing';
import { visitKey } from '$lib/utilities/dashboard-summary';
import { useScopedRoutes } from '../scope-links';

export function useBriefing(overview: () => DashboardOverview, project: () => string) {
	const routes = useScopedRoutes();
	const key = $derived(
		auth.user ? visitKey(auth.user.id, project(), routes.scope) + ':briefing' : null
	);
	let previous = $state<string | null>(null);
	let read = $state<string[]>([]);
	let date = $state<string | null>(null);
	let pick = $state<Topic | null>(null);
	let folded = $state<boolean | null>(null);
	const days = $derived(overview().briefing ?? []);
	const next = $derived(nextBriefing(days, read));
	const index = $derived(date ? days.findIndex((d) => d.date === date) : next.index);
	const position = $derived(index < 0 ? days.length - 1 : index);
	const day = $derived(days[position]);
	const items = $derived(day ? topics.filter((t) => day[t].count > 0) : []);
	const seen = (topic: Topic, entry = day) => read.includes(storyId(entry, topic));
	const unread = $derived(items.filter((t) => !seen(t)));
	const active = $derived(pick && items.includes(pick) ? pick : (unread[0] ?? items[0]));
	const revision = $derived(items.map((t) => storyId(day, t)).join('|'));

	$effect(() => {
		date = pick = null;
		read = [];
		previous = null;
		if (!key) return;
		try {
			// Track an arrival once. Refreshing in the background is still the same visit.
			previous = localStorage.getItem(key + ':visit');
			const saved = JSON.parse(localStorage.getItem(key) ?? '[]');
			if (Array.isArray(saved)) read = saved.filter((v) => typeof v === 'string');
			const snapshot = untrack(overview);
			if (snapshot.briefing?.length) localStorage.setItem(key + ':visit', snapshot.generated_at);
		} catch {
			/* Storage can be disabled. */
		}
	});
	$effect(() => {
		// Reopen a folded briefing when a new batch arrives.
		void revision;
		folded = null;
	});

	function select(index: number, topic?: Topic) {
		if (!days[index]) return;
		date = days[index].date;
		pick = topic ?? null;
		folded = null;
	}
	function toggleRead() {
		// Stay on the current story when completing a day, even if an older one is unread.
		date = day.date;
		const id = storyId(day, active);
		const undo = seen(active);
		const valid = days.flatMap((d) => topics.map((t) => storyId(d, t)));
		read = read.filter((v) => valid.includes(v) && v !== id);
		if (!undo) read = [...read, id];
		if (key) {
			try {
				localStorage.setItem(key, JSON.stringify(read));
			} catch {
				toast.error('Read progress saved for this session only');
			}
		}
		const done = !unread.length;
		if (!undo && !done) pick = unread[0];
		folded = done;
		return done;
	}
	return {
		get next() {
			return next;
		},
		get previous() {
			return previous;
		},
		get days() {
			return days;
		},
		get day() {
			return day;
		},
		get position() {
			return position;
		},
		get items() {
			return items;
		},
		get active() {
			return active;
		},
		get remaining() {
			return unread.length;
		},
		get collapsed() {
			return folded ?? (!!items.length && !unread.length);
		},
		collapse(value: boolean) {
			folded = value;
		},
		choose(topic: Topic) {
			date = day.date;
			pick = topic;
		},
		seen,
		select,
		toggleRead
	};
}
