import { STALE_DAYS } from '$lib/config/dashboard';
import { STORAGE_KEYS } from '$lib/config/storage-keys';
import type { DashboardTargetRow } from '$lib/types/dashboard';
import type { FindingTimelineResult } from '$lib/types/timeline';
import { MS_PER_DAY, utcDaysSince } from './dates';
import type { TargetScope } from './surface-scope';

export function visitKey(user: string, project: string, scope: TargetScope) {
	return [
		STORAGE_KEYS.dashboardVisit,
		user,
		project,
		scope.organizationId ?? '',
		scope.tagId ?? '',
		[...(scope.targetIds ?? [])].sort().join(',')
	].join(':');
}

export function freshness(t: DashboardTargetRow, now: number) {
	if (!t.last_at) return 'never';
	if (Date.parse(t.last_at) < now - STALE_DAYS * MS_PER_DAY) return 'stale';
	return t.last_status === 'completed' ? 'completed' : 'incomplete';
}

export function remediation(result: FindingTimelineResult, since: string, asOf: string) {
	const byId = new Map(result.stats?.runs.map((r) => [r.scan_id, r]));
	const dates = utcDaysSince(since, Date.parse(asOf));
	const data = dates.map((date) => ({ date, opened: 0, fixed: 0, regressed: 0 }));
	const byDate = new Map(data.map((d) => [d.date, d]));
	let seconds = 0,
		runs = 0;
	for (const scan of result.scans) {
		if (!scan.started_at || Date.parse(scan.started_at) < Date.parse(since)) continue;
		const point = byId.get(scan.id);
		const bucket = byDate.get(scan.started_at.slice(0, 10));
		if (!point || !bucket) continue;
		runs++;
		bucket.opened += point.opened;
		bucket.fixed += point.fixed;
		bucket.regressed += point.regressed;
		seconds += point.fixed_seconds;
	}
	const total = (key: 'opened' | 'fixed' | 'regressed') => data.reduce((n, d) => n + d[key], 0);
	const fixed = total('fixed');
	const start = result.scans[0]?.started_at;
	const partial =
		!!start && result.runs > result.scans.length && Date.parse(start) > Date.parse(since);
	return {
		data,
		runs,
		partial,
		opened: total('opened'),
		fixed,
		regressed: total('regressed'),
		meanDays: fixed ? (seconds * 1000) / MS_PER_DAY / fixed : null
	};
}
