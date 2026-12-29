import { describe, expect, it } from 'vitest';
import { CheckState, FindingGroup, FindingState as State, Observation } from '$lib/config/timeline';
import type {
	CheckRow,
	FindingLifespan,
	FindingTimelineResult,
	TimelineScan
} from '$lib/types/timeline';
import type { ScanRead } from '$lib/types/scan';
import type { ScanVulnerabilities, VulnerabilityRead } from '$lib/utilities/vulns';
import {
	completePair,
	gaps,
	previewScope,
	PREVIEW_LIMIT,
	isPriority,
	priorityOrder,
	reviewRow,
	scanHistory,
	spreadOf,
	transitions
} from './review';

const scan = (id: string): TimelineScan => ({
	id,
	started_at: null,
	status: 'completed',
	observation: Observation.OBSERVED
});
const scans = [scan('prior'), scan('current')];
const finding = {
	scan_id: 'current',
	template_name: 'Example',
	severity: 'medium',
	is_kev: false,
	is_new: false,
	evidence: 'observed'
} as VulnerabilityRead;
function life(previous: State, state: State, overrides: Partial<FindingLifespan> = {}) {
	return {
		cells: [{ state: previous }, { state }],
		state,
		group: FindingGroup.OPEN,
		finding,
		...overrides
	} as FindingLifespan;
}
const result = (...items: FindingLifespan[]) =>
	({ items, scans, total: items.length }) as FindingTimelineResult;
function check(before: number, after: number, state = CheckState.TESTED) {
	return {
		cells: [
			{ state, hosts: before },
			{ state: CheckState.TESTED, hosts: after }
		]
	} as CheckRow;
}

describe('finding changes', () => {
	it('keeps missing coverage separate from a verified retest and omits suppressed findings', () => {
		const rows = result(
			life(State.OPEN, State.FIXED),
			life(State.OPEN, State.NOT_TESTED),
			life(State.REGRESSED, State.OPEN),
			life(State.FIXED, State.REGRESSED),
			life(State.UNSEEN, State.OPEN, { is_new: true }),
			life(State.NOT_TESTED, State.OPEN),
			life(State.OPEN, State.OPEN, { group: FindingGroup.SET_ASIDE }),
			life(State.FIXED, State.FIXED)
		);
		const groups = transitions(rows, 'current', 4);
		expect(groups?.clean).toEqual([rows.items[0]]);
		expect(groups?.untested).toEqual([rows.items[1]]);
		expect(groups?.again).toEqual([rows.items[2]]);
		expect(groups?.returned).toEqual([rows.items[3]]);
		expect(groups?.first).toEqual([rows.items[4]]);
		expect(groups?.other).toEqual([rows.items[5]]);
	});
	it('requires two completed and observed scans ending in the selected run', () => {
		expect(completePair(scans, 'current')).toBe(true);
		expect(completePair(scans, 'prior')).toBe(false);
		expect(completePair([scan('current')], 'current')).toBe(false);
		expect(completePair([{ ...scan('prior'), status: 'failed' }, scan('current')], 'current')).toBe(
			false
		);
		expect(
			completePair(
				[scan('prior'), { ...scan('current'), observation: Observation.PARTIAL }],
				'current'
			)
		).toBe(false);
	});
	it('withholds totals for partial pages, mismatched cells and historical observations', () => {
		const rows = result(life(State.OPEN, State.OPEN));
		expect(transitions({ ...rows, total: 101 }, 'current')).toBeNull();
		expect(transitions(rows, 'current', 2)).toBeNull();
		expect(transitions(result(life(State.OPEN, State.FIXED, { cells: [] })), 'current')).toBeNull();
		const old = life(State.OPEN, State.OPEN, { finding: { ...finding, scan_id: 'prior' } });
		expect(transitions(result(old), 'current')).toBeNull();
		expect(transitions(result(), 'current', 0)).toBeNull();
	});
	it('retains verified clean outcomes when no findings remain', () => {
		const clean = life(State.OPEN, State.FIXED);
		expect(transitions(result(clean), 'current', 0)?.clean).toEqual([clean]);
	});
});
describe('review order and context', () => {
	it('only reports growth for checks with matches in both tested runs', () => {
		expect(spreadOf(check(1, 4))).toEqual({ previous: 1, current: 4 });
		expect(spreadOf(check(0, 4))).toBeUndefined();
		expect(spreadOf(check(3, 3))).toBeUndefined();
		expect(spreadOf(check(1, 4, CheckState.NOT_TESTED))).toBeUndefined();
		expect(spreadOf(check(1, 4, CheckState.NOT_IN_LIBRARY))).toBeUndefined();
	});
	it('distinguishes a new check, wider reach, a baseline and a new observation', () => {
		const fresh = { ...finding, is_new: true };
		expect(reviewRow(fresh, true).reason).toBe('Baseline');
		expect(reviewRow(fresh, false).reason).toBe('First seen');
		expect(
			reviewRow(fresh, false, undefined, { ...check(0, 4), library_scan_id: 'current' }).reason
		).toBe('New template');
		expect(reviewRow(fresh, false, undefined, check(1, 4)).reason).toBe('Wider impact');
		expect(reviewRow(fresh, false, life(State.OPEN, State.OPEN, { is_new: false })).reason).toBe(
			'Seen again'
		);
	});
	it('prioritizes severity and a return in this scan over an older regression', () => {
		const prior = reviewRow(
			finding,
			false,
			life(State.REGRESSED, State.OPEN, { returned_scan_id: 'prior' })
		);
		const returned = reviewRow(
			finding,
			false,
			life(State.FIXED, State.REGRESSED, { returned_scan_id: 'current' })
		);
		const critical = reviewRow({ ...finding, severity: 'critical' }, false);
		const kev = reviewRow({ ...finding, is_kev: true }, false);
		expect([prior, kev, returned, critical].sort(priorityOrder)).toEqual([
			critical,
			returned,
			kev,
			prior
		]);
		expect([prior, kev, returned, critical].filter(isPriority)).toEqual([kev, returned, critical]);
	});
});
describe('coverage and comparison', () => {
	it('counts each dropped host once across tiers while retaining its reasons', () => {
		const a = { host: 'first.example', reason: 'time_budget' };
		const v = {
			coverage: [{ hosts_dropped: [a] }, { hosts_dropped: [a, { ...a, reason: 'unavailable' }] }]
		} as ScanVulnerabilities;
		expect(gaps(v)).toEqual([{ host: a.host, reason: 'time budget · unavailable' }]);
		expect(gaps(null)).toEqual([]);
	});
	it('trends only older completed runs with matching target and scope', () => {
		const current = {
			id: 'chosen',
			scope: 'full',
			status: 'completed',
			target_id: 'a',
			created_at: '2026-12-20'
		} as ScanRead;
		const first = { ...current, id: 'first', created_at: '2026-12-10' };
		const second = { ...current, id: 'second', created_at: '2026-12-15' };
		expect(
			scanHistory(
				[
					second,
					{ ...first, target_id: 'b' },
					{ ...first, project_id: 'other' },
					{ ...first, staged: false },
					{ ...first, status: 'failed' },
					current,
					{ ...first, scope: 'focused' },
					{ ...first, started_at: '2026-12-21' },
					first
				],
				current
			)
		).toEqual([first, second, current]);
	});
});

describe('large scan preview', () => {
	it('bounds history to the result page and deduplicates checks without limiting their hosts', () => {
		const rows = Array.from({ length: 10000 }, (_, i) => ({
			...finding,
			id: String(i),
			template_id: 'example-' + (i % 3)
		}));
		const scope = previewScope(rows);
		expect(scope.ids).toEqual(rows.slice(0, PREVIEW_LIMIT).map((r) => r.id));
		expect(scope.templates).toEqual(['example-0', 'example-1', 'example-2']);
	});
	it('keeps a sampled page from being treated as a full retest', () => {
		const sample = Array.from({ length: PREVIEW_LIMIT }, () => life(State.OPEN, State.OPEN));
		expect(transitions(result(...sample), 'current', 9741)).toBeNull();
	});
});
