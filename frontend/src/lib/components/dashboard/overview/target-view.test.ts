import { describe, expect, it } from 'vitest';
import { defaultView, filterTargets, reviewTargets, sortBy } from './target-view';

const rows = [
	{
		value: 'delta.example',
		assets: null,
		findings: null,
		counts: {},
		fresh: null,
		monitored: false
	},
	{ value: 'beta.example', assets: 1, findings: 2, counts: { high: 2 }, fresh: 1, monitored: true },
	{
		value: 'alpha.example',
		assets: 10,
		findings: 2,
		counts: { high: 1, critical: 1 },
		fresh: 0,
		monitored: false
	},
	{ value: 'gamma.example', assets: 0, findings: 0, counts: {}, fresh: 0, monitored: false }
].map((row) => ({ ...row, counts: row.counts as Record<string, number> }));

describe('dashboard target table', () => {
	it('combines name and severity without changing the source order or totals', () => {
		const found = filterTargets(rows, { ...defaultView, query: '  ALPHa ', severity: 'high' });
		expect(found.map((t) => t.value)).toEqual(['alpha.example']);
		expect(found[0].findings).toBe(2);
		expect(rows[0].value).toBe('delta.example');
		expect(filterTargets(rows, { ...defaultView, query: 'beta', severity: 'critical' })).toEqual(
			[]
		);
	});
	it('keeps missing counts after zero in both directions and orders ties by name', () => {
		const asc = sortBy(defaultView, 'findings');
		expect(filterTargets(rows, asc).map((t) => t.value)).toEqual([
			'gamma.example',
			'alpha.example',
			'beta.example',
			'delta.example'
		]);
		expect(filterTargets(rows, sortBy(asc, 'findings')).map((t) => t.findings)).toEqual([
			2,
			2,
			0,
			null
		]);
		expect(rows[0].value).toBe('delta.example');
	});
	it('uses alphabetical order for names and highest first for counts and scheduling', () => {
		expect(filterTargets(rows, sortBy(defaultView, 'value'))[0].value).toBe('alpha.example');
		expect(filterTargets(rows, sortBy(defaultView, 'monitored'))[0].value).toBe('beta.example');
		expect(filterTargets(rows, sortBy(defaultView, 'assets'))[0].assets).toBe(10);
	});
});

describe('target review', () => {
	const now = '2026-12-23T12:00:00Z';
	const targets = rows.map((row, i) => ({
		...row,
		id: row.value,
		last_completed_id: null,
		last_at: [null, now, '2026-11-01T00:00:00Z', now][i],
		last_status: ([null, 'completed', 'completed', 'failed'] as const)[i]
	}));

	it('prioritizes critical findings even when another target has more findings', () => {
		const input = targets.map((t) => (t.monitored ? { ...t, findings: 25 } : t));
		const groups = reviewTargets(input, now);
		expect(groups.all.map((t) => t.value)).toEqual([
			'alpha.example',
			'beta.example',
			'gamma.example',
			'delta.example'
		]);
		expect(groups.critical.map((t) => t.value)).toEqual(['alpha.example']);
		expect(input[0].findings).toBeNull();
	});
	it('keeps stale, interrupted and missing assessments distinct from scheduling', () => {
		const groups = reviewTargets(
			targets.map((t) => ({ ...t, monitored: t.value === 'gamma.example' })),
			now
		);
		expect(groups.gaps.map((t) => t.value)).toEqual([
			'alpha.example',
			'gamma.example',
			'delta.example'
		]);
		expect(groups.unscheduled.map((t) => t.value)).toEqual([
			'alpha.example',
			'beta.example',
			'delta.example'
		]);
	});
});
