import { describe, it, expect } from 'vitest';
import type { FindingTimelineResult } from '$lib/types/timeline';
import { freshness, remediation, visitKey } from './dashboard-summary';
import { MS_PER_DAY } from './dates';

const now = '2026-07-14T12:00:00Z';
const since = '2026-07-07T12:00:00Z';
const earlier = '2026-07-07T11:59:00Z';

describe('dashboard visit', () => {
	it('isolates users, project and target filters without depending on target order', () => {
		const key = visitKey('u', 'p', { targetIds: ['a', 'b'] });
		expect(key).toBe(visitKey('u', 'p', { targetIds: ['b', 'a'] }));
		expect(key).not.toBe(visitKey('v', 'p', { targetIds: ['a', 'b'] }));
		expect(key).not.toBe(visitKey('u', 'q', { targetIds: ['a', 'b'] }));
		expect(key).not.toBe(visitKey('u', 'p', { targetIds: ['a', 'b'], tagId: 't' }));
	});
});
it('distinguishes an unsuccessful last run from fresh coverage', () => {
	const t = {
		id: '1',
		value: 'test.example',
		monitored: true,
		last_at: since,
		last_completed_id: '2',
		last_status: 'failed' as const
	};
	const at = Date.parse(now);
	expect(freshness(t, at)).toBe('incomplete');
	expect(freshness({ ...t, last_status: 'completed' }, at)).toBe('completed');
	expect(freshness({ ...t, last_at: null }, at)).toBe('never');
	expect(freshness(t, at + 30 * MS_PER_DAY)).toBe('stale');
});
it('counts fixes only once, sums same-day changes and excludes earlier runs', () => {
	const scans = [earlier, since, '2026-07-07T15:00:00Z'].map((started_at, i) => ({
		started_at,
		id: String(i)
	}));
	const runs = scans.map(({ id }) => ({
		scan_id: id,
		fixed: 1,
		opened: 1,
		regressed: 0,
		fixed_seconds: (Number(id) + 1) * 86400
	}));
	const result = { runs: 3, scans, stats: { runs } } as FindingTimelineResult;
	const summary = remediation(result, since, now);
	expect(summary.fixed).toBe(2);
	expect(summary.meanDays).toBe(2.5);
	expect(summary.data[0].opened).toBe(2);
	expect(remediation(result, now, now).meanDays).toBeNull();
});
