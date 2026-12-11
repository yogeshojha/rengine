import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const list = vi.fn();
const rescan = vi.fn();

vi.mock('$lib/api/scans', () => ({
	scansApi: {
		rechecks: (...args: unknown[]) => list(...args),
		rescan: (...args: unknown[]) => rescan(...args)
	}
}));
vi.mock('$lib/utilities/rechecks', async (importOriginal) => ({
	...(await importOriginal<typeof import('$lib/utilities/rechecks')>()),
	isRecheckLive: (r: { status: string }) => r.status === 'running'
}));

const { rechecks } = await import('./rechecks.svelte');

const running = [{ asset_key: 'a.example.com', status: 'running' }];
const run = {
	stage_titles: [],
	scans: [
		{
			id: 'r1',
			parent_scan_id: 's1',
			status: 'running',
			created_at: '2026-11-23T00:00:00Z',
			execution_config: { seed_assets: [{ kind: 'host', value: 'a.example.com' }] }
		}
	]
};

async function settle() {
	await Promise.resolve();
	await Promise.resolve();
}

describe('recheck polling', () => {
	beforeEach(() => {
		vi.useFakeTimers();
		list.mockReset();
		list.mockResolvedValue(running);
		rescan.mockReset();
		rescan.mockResolvedValue(run);
		rechecks.reset();
	});

	afterEach(() => vi.useRealTimers());

	it('polls while a table watches the scan', async () => {
		rechecks.watch('s1', 'p1');
		await settle();
		expect(list).toHaveBeenCalledTimes(1);
		await vi.advanceTimersByTimeAsync(3000);
		expect(list).toHaveBeenCalledTimes(2);
	});

	it('stops when the last table unwatches', async () => {
		rechecks.watch('s1', 'p1');
		rechecks.watch('s1', 'p1');
		await settle();
		rechecks.unwatch('s1');
		await vi.advanceTimersByTimeAsync(3000);
		const calls = list.mock.calls.length;
		rechecks.unwatch('s1');
		await vi.advanceTimersByTimeAsync(30_000);
		expect(list).toHaveBeenCalledTimes(calls);
	});

	it('does not re-arm when the table leaves before the load answers', async () => {
		rechecks.watch('s1', 'p1');
		rechecks.unwatch('s1');
		await settle();
		await vi.advanceTimersByTimeAsync(30_000);
		expect(list).toHaveBeenCalledTimes(1);
	});

	it('polls a rescan parent while a project-wide table follows rescans', async () => {
		await rechecks.rescan('p1', { selection: { dimension: 'web_assets', picks: [] } });
		await vi.advanceTimersByTimeAsync(30_000);
		expect(list).not.toHaveBeenCalled();
		const unfollow = rechecks.watchRescans('p1');
		await settle();
		expect(list).toHaveBeenCalledWith('p1', 's1');
		await vi.advanceTimersByTimeAsync(3000);
		expect(list).toHaveBeenCalledTimes(2);
		unfollow();
		await vi.advanceTimersByTimeAsync(30_000);
		expect(list).toHaveBeenCalledTimes(2);
	});

	it('forgets a rescan parent once its rechecks settle', async () => {
		await rechecks.rescan('p1', { selection: { dimension: 'web_assets', picks: [] } });
		list.mockResolvedValue([{ asset_key: 'a.example.com', status: 'completed' }]);
		rechecks.watchRescans('p1');
		await settle();
		list.mockClear();
		rechecks.watchRescans('p1');
		await settle();
		expect(list).not.toHaveBeenCalled();
	});

	it('follows rescans of the given project only', async () => {
		await rechecks.rescan('p1', { selection: { dimension: 'web_assets', picks: [] } });
		rechecks.watchRescans('p2');
		await settle();
		expect(list).not.toHaveBeenCalled();
	});
});
