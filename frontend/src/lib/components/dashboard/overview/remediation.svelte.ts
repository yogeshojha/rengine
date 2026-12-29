import { SurfaceDimension } from '$lib/config/surface';
import { vulnerabilitiesApi } from '$lib/api/vulnerabilities';
import { ROUTES } from '$lib/config/routes';
import {
	DEFAULT_TIMELINE_WINDOW,
	FindingTimelineMode,
	FINDINGS_TIMELINE_VIEW,
	FindingSort
} from '$lib/config/timeline';
import type { FindingTimelineResult } from '$lib/types/timeline';
import { compileVulnQuery, emptyVulnQuery } from '$lib/utilities/vulns';
import { remediation } from '$lib/utilities/dashboard-summary';
import type { DashboardOverview } from '$lib/types/dashboard';

export function useRemediation(
	read: () => DashboardOverview,
	project: () => string,
	visible: () => boolean
) {
	const overview = $derived(read());
	let chosen = $state('');
	const targets = $derived(overview.targets.filter((t) => t.last_completed_id));
	const preferred = $derived(
		overview.changes.find(
			(c) =>
				c.new[SurfaceDimension.VULNERABILITIES] ||
				c.first.includes(SurfaceDimension.VULNERABILITIES)
		)?.target_id
	);
	const target = $derived(targets.find((t) => t.id === (chosen || preferred)) ?? targets[0]);
	let result = $state<FindingTimelineResult | null>(null);
	let failed = $state(false);
	let retry = $state(0);
	const summary = $derived(
		result?.stats ? remediation(result, overview.since, overview.generated_at) : null
	);
	const age = $derived(result?.stats?.oldest_critical_days);
	const link = $derived(
		target?.last_completed_id
			? ROUTES.results('vulnerabilities', target.last_completed_id, {
					vuln_view: FINDINGS_TIMELINE_VIEW,
					vuln_window: String(DEFAULT_TIMELINE_WINDOW)
				})
			: undefined
	);
	$effect(() => {
		if (!visible()) return;
		const scan = target?.last_completed_id;
		void retry;
		void overview.generated_at;
		let current = true;
		failed = false;
		result = null;
		if (!scan) return;
		void vulnerabilitiesApi
			.timeline(project(), scan, {
				...compileVulnQuery(emptyVulnQuery(), FindingSort.AGE, -1, 0, 1),
				mode: FindingTimelineMode.LIFESPANS,
				window: DEFAULT_TIMELINE_WINDOW,
				flag: null
			})
			.then((data) => {
				if (current) {
					result = data;
					failed = !!data.error || !data.stats;
				}
			})
			.catch(() => {
				if (current) failed = true;
			});
		return () => {
			current = false;
		};
	});

	return {
		get target() {
			return target;
		},
		get targets() {
			return targets;
		},
		get summary() {
			return summary;
		},
		get link() {
			return link;
		},
		get age() {
			return age;
		},
		get failed() {
			return failed;
		},
		get error() {
			return result?.error?.message;
		},
		select(id: string) {
			chosen = id;
		},
		retry() {
			retry++;
		}
	};
}
