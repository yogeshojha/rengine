import { describe, expect, it } from 'vitest';
import { currentReview } from './report';

describe('Private review progress', () => {
	const counts = { host_count: 2, finding_count: 3, latest_at: '2026-12-23T13:00:00Z' };
	const group = { ...counts, id: 'group', discovered_at: '2026-12-22T10:00:00Z' };
	const mark = { ...counts, finding_id: group.id, id: 'review' };
	it('accepts the decision for an unchanged group', () => {
		expect(currentReview(group, mark)).toBe(true);
		expect(currentReview(group)).toBe(false);
	});
	it.each([
		{ host_count: 3 },
		{ finding_count: 4 },
		{ latest_at: '2026-12-24T02:00:00Z' },
		{ id: 'other' }
	])('returns changed groups to pending for %o', (change) => {
		expect(currentReview({ ...group, ...change }, mark)).toBe(false);
	});
});
