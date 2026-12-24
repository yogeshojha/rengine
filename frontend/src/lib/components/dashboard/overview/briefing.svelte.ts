import { toast } from 'svelte-sonner';
import { auth } from '$lib/stores/auth.svelte';
import type { DashboardOverview } from '$lib/types/dashboard';
import { storyId, topics, type Topic } from '$lib/utilities/briefing';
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
	const index = $derived(days.findIndex((d) => d.date === date));
	const position = $derived(index < 0 ? days.length - 1 : index);
	const day = $derived(days[position]);
	const items = $derived(day ? topics.filter((t) => day[t].count > 0) : []);
	const seen = (topic: Topic, entry = day) => read.includes(storyId(entry, topic));
	let visitScope: string | null = null;
	$effect(() => {
		const stamp = overview().generated_at;
		if (!key || !days.length) return;
		try {
			if (visitScope !== key) {
				visitScope = key;
				previous = localStorage.getItem(key + ':visit');
			}
			localStorage.setItem(key + ':visit', stamp);
		} catch {
			previous = null;
		}
	});
	const unread = $derived(items.filter((t) => !seen(t)));
	const active = $derived(pick && items.includes(pick) ? pick : (unread[0] ?? items[0]));
	const revision = $derived(items.map((t) => storyId(day, t)).join('|'));

	$effect(() => {
		date = pick = null;
		read = [];
		if (!key) return;
		try {
			const saved = JSON.parse(localStorage.getItem(key) ?? '[]');
			if (Array.isArray(saved)) read = saved.filter((v) => typeof v === 'string');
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
		date = index === days.length - 1 ? null : days[index].date;
		pick = topic ?? null;
		folded = null;
	}
	function toggleRead() {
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
			pick = topic;
		},
		seen,
		select,
		toggleRead
	};
}
