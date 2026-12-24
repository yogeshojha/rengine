import { describe, expect, it } from 'vitest';
import { dayRange, previousWeeks, visitRange } from './changes';
import type { BriefingDay } from '$lib/types/dashboard';

describe('Dashboard periods', () => {
	const stamp = '2026-12-24T06:15:25.100001Z';
	it('caps today at the overview timestamp and includes the final microsecond of past days', () => {
		expect(dayRange('2026-12-24', stamp).end).toBe(stamp);
		expect(dayRange('2026-12-23', stamp)).toEqual({
			start: '2026-12-23T00:00:00Z',
			end: '2026-12-23T23:59:59.999999Z'
		});
	});
	it('does not manufacture history for a new visitor, a broken record or a future timestamp', () => {
		for (const last of [null, 'broken', '2027-01-05'])
			expect(visitRange(last, '2026-11-24', stamp)).toBeNull();
	});
	it('reports partial history when the last visit predates available results', () => {
		expect(visitRange('2026-10-01T00:00:00Z', '2026-11-24', stamp)).toEqual({
			start: '2026-11-24T00:00:00Z',
			end: stamp,
			clipped: true
		});
	});
	it('compares two adjacent full weeks and excludes the unfinished day', () => {
		const days = Array.from(
			{ length: 15 },
			(_, i) =>
				({
					date: String(i),
					runs: i === 14 ? 100 : 1,
					critical: { count: i < 7 ? 1 : 2 },
					coverage: { count: 0 },
					web_assets: { count: 1 }
				}) as BriefingDay
		);
		expect(previousWeeks(days)).toEqual({
			prior: { start: '0', end: '6', runs: 7, counts: [7, 0, 7] },
			recent: { start: '7', end: '13', runs: 7, counts: [14, 0, 7] }
		});
		expect(previousWeeks(days.slice(1))).toBeNull();
	});
});
