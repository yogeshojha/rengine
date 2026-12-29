import { untrack } from 'svelte';
import { dashboardApi } from '$lib/api/dashboard';
import { bountyProgramsApi } from '$lib/api/bounty-programs';
import { EVENT_PAGE_SIZE } from '$lib/config/bounty-programs';
import { auth } from '$lib/stores/auth.svelte';
import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
import type { DashboardOverview } from '$lib/types/dashboard';
import { visitKey } from '$lib/utilities/dashboard-summary';
import { useScopedRoutes } from '../scope-links';

const IDLE_REFRESH_MS = 60_000;

interface Feed<T> {
	readonly data: T | null;
	readonly failed: boolean;
	retry: () => void;
}

// The preview and expanded dialog share one request. Keep the previous result
// during a refresh only when it belongs to the same user, scope and period.
function useFeed<T>(
	key: () => string | null,
	snapshot: () => string,
	load: () => Promise<T>
): Feed<T> {
	let result = $state.raw<{ key: string; data: T } | null>(null);
	let failed = $state(false);
	let retry = $state(0);
	const identity = $derived(key());
	$effect(() => {
		const id = identity;
		failed = false;
		if (!id) {
			result = null;
			return;
		}
		void retry;
		snapshot();
		let current = true;
		let timer: ReturnType<typeof setTimeout> | undefined;
		let due = false;
		function refresh() {
			if (due && !document.hidden) retry++;
		}
		document.addEventListener('visibilitychange', refresh);
		untrack(load)
			.then((data) => {
				if (current) result = { key: id, data };
			})
			.catch(() => {
				if (current) failed = true;
			})
			.finally(() => {
				if (!current) return;
				timer = setTimeout(() => {
					due = true;
					refresh();
				}, IDLE_REFRESH_MS);
			});
		return () => {
			current = false;
			clearTimeout(timer);
			document.removeEventListener('visibilitychange', refresh);
		};
	});
	return {
		get data() {
			return result?.key === identity ? result.data : null;
		},
		get failed() {
			return failed;
		},
		retry: () => retry++
	};
}

type Context = () => { projectId: string; overview: DashboardOverview };

export function useActivity(context: Context) {
	const routes = useScopedRoutes();
	return useFeed(
		() => {
			const { projectId, overview } = context();
			if (!overview.targets_total || !dashboardLayout.visible('activity')) return null;
			return visitKey(auth.user?.id ?? '', projectId, routes.scope) + ':' + overview.window;
		},
		() => context().overview.generated_at,
		() => dashboardApi.activity(context().projectId, context().overview.window, routes.scope)
	);
}

export function usePrograms(context: Context) {
	return useFeed(
		() =>
			dashboardLayout.visible('programs')
				? [auth.user?.id, context().projectId, context().overview.window].join(':')
				: null,
		() => context().overview.generated_at,
		async () => {
			const { projectId, overview } = context();
			void bountyVocabulary.load();
			const [summary, events] = await Promise.all([
				dashboardApi.programs(projectId, overview.window),
				bountyProgramsApi.events(1, EVENT_PAGE_SIZE)
			]);
			const since = Date.parse(summary.since);
			return { summary, updates: events.items.filter((e) => Date.parse(e.created_at) >= since) };
		}
	);
}
