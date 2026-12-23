import { freshness } from '$lib/utilities/dashboard-summary';
import type { targetRows } from './report';

type Row = ReturnType<typeof targetRows>[number];
export type Column = 'value' | 'assets' | 'findings' | 'fresh' | 'monitored';
export type TargetView = {
	searching: boolean;
	query: string;
	severity: string | null;
	sort: Column;
	descending: boolean;
};

export const defaultView: TargetView = {
	searching: false,
	query: '',
	severity: null,
	sort: 'findings',
	descending: true
};

export function sortBy(view: TargetView, sort: Column): TargetView {
	return { ...view, sort, descending: sort === view.sort ? !view.descending : sort !== 'value' };
}

export function filterTargets<T extends Pick<Row, Column | 'counts'>>(rows: T[], view: TargetView) {
	const { severity, sort, descending } = view;
	const query = view.query.trim().toLowerCase();
	return rows
		.filter((t) => (!severity || t.counts[severity] > 0) && t.value.toLowerCase().includes(query))
		.sort((a, b) => {
			const av = a[sort],
				bv = b[sort];
			if (av === bv) return a.value.localeCompare(b.value);
			if (av === null) return 1;
			if (bv === null) return -1;
			const diff = typeof av === 'string' ? av.localeCompare(String(bv)) : Number(av) - Number(bv);
			return descending ? -diff : diff;
		});
}

export type ReviewFilter = 'all' | 'critical' | 'gaps' | 'unscheduled';

export function reviewTargets(rows: Row[], asOf: string) {
	const now = Date.parse(asOf);
	// Critical findings come first. Break ties using open findings, then target name.
	const all = [...rows].sort(
		(a, b) =>
			(b.counts.critical ?? 0) - (a.counts.critical ?? 0) ||
			(b.findings ?? -1) - (a.findings ?? -1) ||
			a.value.localeCompare(b.value)
	);
	return {
		all,
		critical: all.filter((t) => t.counts.critical > 0),
		gaps: all.filter((t) => freshness(t, now) !== 'completed'),
		unscheduled: all.filter((t) => !t.monitored)
	};
}
