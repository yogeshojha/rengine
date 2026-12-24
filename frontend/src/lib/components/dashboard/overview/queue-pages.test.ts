import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { DashboardFinding, DashboardRisk, ReviewMark } from '$lib/types/dashboard';
import { loadQueuePages } from './queue-pages';

const { queue, reviews } = vi.hoisted(() => ({ queue: vi.fn(), reviews: vi.fn() }));
vi.mock('$lib/api/dashboard', () => ({ dashboardApi: { queue, reviews } }));

const group = (id: string) =>
	({
		id,
		severity: 'critical',
		host_count: 1,
		finding_count: 2,
		latest_at: '2026-12-24T12:00:00Z'
	}) as DashboardFinding;
const page = (ids: string[], total = 3) =>
	({ queue: ids.map(group), review_groups: total }) as DashboardRisk;
const reviewed = (id: string) => ({ ...group(id), finding_id: id, id: 'mark-' + id }) as ReviewMark;
const request = {
	project: 'p',
	scope: { tagId: 'tag' },
	depth: 0,
	risk: page(['one']),
	current: () => true
};

describe('Review queue pagination', () => {
	beforeEach(() => {
		queue.mockReset();
		reviews.mockReset().mockResolvedValue([]);
	});
	it('reads past fully reviewed pages and stops as soon as work is available', async () => {
		reviews.mockResolvedValueOnce([reviewed('one')]).mockResolvedValueOnce([reviewed('two')]);
		queue.mockResolvedValueOnce(page(['two'], 4)).mockResolvedValueOnce(page(['three'], 4));
		const result = await loadQueuePages({ ...request, risk: page(['one'], 4) });
		expect(result?.groups.map((f) => f.id)).toEqual(['one', 'two', 'three']);
		expect(queue.mock.calls).toEqual([
			['p', request.scope, 1],
			['p', request.scope, 2]
		]);
		expect(Object.keys(result?.marks ?? {})).toEqual(['one', 'two']);
	});
	it('preserves the previous depth on refresh even when new pending work arrives first', async () => {
		queue.mockResolvedValueOnce(page(['two'])).mockResolvedValueOnce(page(['three']));
		const result = await loadQueuePages({ ...request, depth: 3 });
		expect(result?.groups).toHaveLength(3);
	});
	it('checks only new groups when appending a page', async () => {
		queue.mockResolvedValueOnce(page(['two', 'three']));
		const result = await loadQueuePages({
			...request,
			append: { groups: [group('one')], marks: { one: reviewed('one') } }
		});
		expect(reviews.mock.calls).toEqual([['p', ['two', 'three']]]);
		expect(result?.marks?.one).toEqual(reviewed('one'));
	});
	it.each([page(['one']), page([]), page(['two'], 5), page(['two', 'two'])])(
		'stops on inconsistent pagination',
		async (next) => {
			reviews.mockResolvedValueOnce([reviewed('one')]);
			queue.mockResolvedValueOnce(next);
			const result = await loadQueuePages(request);
			expect(result?.groups).toHaveLength(1);
			expect(result?.pageError).toBe('changed');
			expect(queue).toHaveBeenCalledTimes(1);
		}
	);
	it('retains findings without inferring review status if private progress is unavailable', async () => {
		reviews.mockRejectedValueOnce(new Error());
		const result = await loadQueuePages(request);
		expect(result?.groups).toEqual(request.risk.queue);
		expect(result?.marks).toBeNull();
		expect(queue).not.toHaveBeenCalled();
	});
	it('leaves an interrupted page retryable', async () => {
		reviews.mockResolvedValueOnce([reviewed('one')]);
		queue.mockRejectedValueOnce(new Error());
		expect((await loadQueuePages(request))?.pageError).toBe('offline');
		expect(queue).toHaveBeenCalledTimes(1);
	});
	it('stops after a scope change and respects the review lookup limit', async () => {
		const risk = page(
			Array.from({ length: 44 }, (_, i) => String(i)),
			44
		);
		expect(await loadQueuePages({ ...request, risk, current: () => false })).toBeUndefined();
		expect(reviews).toHaveBeenCalledTimes(1);
		expect(reviews.mock.calls[0][1]).toHaveLength(40);
	});
});
