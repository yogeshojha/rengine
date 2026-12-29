import { describe, it, expect } from 'vitest';
import type { ScanRead } from '$lib/types/scan';
import type { TargetSummaryRead } from '$lib/types/target-summary';
import { SURFACE, SurfaceDimension } from '$lib/config/surface';
import { previousRun, runCount, runEvent } from './history';

const full = { id: 'a', scope: 'full', status: 'completed' } as ScanRead;
const baseline = { ...full, id: 'b', is_first_scan: true, new_subdomains: 20 };
const rescan = { ...full, id: 'r', scope: 'focused' } as ScanRead;

describe('target scan history', () => {
	it('keeps a first scan and a focused rescan distinct from new assets', () => {
		expect(runEvent(baseline).label).toBe('Baseline');
		expect(runEvent({ ...rescan, new_subdomains: 1 }).label).toBe('Rescan');
		expect(runEvent({ ...full, new_subdomains: 1, gone_subdomains: 4 }).detail).toBe(
			'1 new web asset · 4 assets not seen'
		);
	});
	it('shows failures and incomplete coverage without inferring a change in findings', () => {
		expect(runEvent({ ...full, status: 'failed', new_subdomains: 2 }).label).toBe('Failed');
		expect(runEvent(full, 2).label).toBe('2 missed');
		const findings = { critical: 1, high: 0, medium: 0, covered: true };
		expect(runEvent({ ...full, findings }).label).toBe('1 critical');
		expect(runEvent({ ...baseline, findings })).toMatchObject({
			label: 'Baseline',
			detail: '1 critical finding'
		});
		expect(runEvent({ ...full, findings: { ...findings, scan_id: 'b' } }).label).toBe('Completed');
	});
	it('uses counts only on their source scan and distinguishes missing coverage from zero', () => {
		const web = SURFACE[SurfaceDimension.WEB_ASSETS];
		const summary = {
			surface: [{ key: web.key, scan_id: 'b', covered: true, value: 0 }]
		} as TargetSummaryRead;
		expect(runCount(baseline, web, summary)).toBe(0);
		expect(runCount(full, web, summary)).toBeNull();
		expect(runCount({ ...full, subdomains_found: 17 }, web, summary)).toBe(17);
	});
	it('compares closed full runs across rescans, active runs and unstaged attempts', () => {
		const history = [
			full,
			rescan,
			{ ...full, id: 'c', staged: false },
			{ ...full, id: 'd', status: 'paused' as const },
			baseline
		];
		expect(previousRun(history, full)).toBe(baseline);
		expect(previousRun(history, rescan)).toBeUndefined();
		expect(previousRun(history, history[3])).toBeUndefined();
		expect(previousRun(history, baseline)).toBeUndefined();
	});
});
