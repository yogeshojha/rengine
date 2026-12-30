import { describe, expect, it } from 'vitest';
import { setupStage, baselineSummary } from './setup';
import type { DashboardTargetRow } from '$lib/types/dashboard';
import type { ScanStatus } from '$lib/types/scan';

const target = (status: ScanStatus | null, day = 12): DashboardTargetRow => ({
	id: 'test',
	value: 'test.example',
	last_status: status,
	last_at: status ? '2026-12-' + day + 'T00:00:00Z' : null,
	last_completed_id: null,
	monitored: false
});
const live = (status: ScanStatus, liveAt = 20) => ({ overviewAt: 10, liveAt, statuses: [status] });
const empty = { targets_total: 0, targets_assessed: 0, runs_completed: 0, targets: [] };
const saved = { ...empty, targets_total: 1, targets: [target(null)] };
const first = { ...saved, runs_completed: 1, targets_assessed: 1 };

describe('first workspace', () => {
	it('does not mistake filtered or established projects for setup', () => {
		expect(setupStage(empty, false)).toBe('empty');
		expect(setupStage(empty, true)).toBe('dashboard');
		expect(setupStage(saved, true)).toBe('dashboard');
		expect(setupStage({ ...first, runs_completed: 2 }, false)).toBe('dashboard');
	});
	it('keeps a saved inventory separate from an assessment', () => {
		expect(setupStage(saved, false)).toBe('inventory');
		expect(setupStage(saved, false, live('running'))).toBe('running');
	});
	it('uses the newer snapshot when the header and dashboard disagree', () => {
		const paused = { ...saved, targets: [target('paused')] };
		const failed = { ...saved, targets: [target('failed')] };
		expect(setupStage(paused, false, live('pending', 5))).toBe('paused');
		expect(setupStage(failed, false, live('running', 5))).toBe('failed');
		expect(setupStage(failed, false, live('pending', 10))).toBe('failed');
		expect(setupStage({ ...saved, targets: [target('running')] }, false, live('paused'))).toBe(
			'paused'
		);
	});
	it.each(['pending', 'paused', 'running', 'failed', 'cancelled'] as const)(
		'handles %s without showing a baseline',
		(status) => {
			expect(setupStage({ ...saved, targets: [target(status)] }, false)).toBe(status);
		}
	);
	it('uses the latest interrupted run unless another target is active', () => {
		const interrupted = {
			...saved,
			targets_total: 2,
			targets: [target('failed', 10), target('cancelled', 11)]
		};
		expect(setupStage(interrupted, false)).toBe('cancelled');
		expect(setupStage(interrupted, false, live('pending'))).toBe('pending');
	});
	it('recognizes a batch of first observations until a repeat assessment', () => {
		expect(
			setupStage({ ...first, targets_total: 3, targets_assessed: 3, runs_completed: 3 }, false)
		).toBe('baseline');
		expect(
			setupStage({ ...first, targets_total: 3, targets_assessed: 2, runs_completed: 3 }, false)
		).toBe('dashboard');
	});
	it('distinguishes missing coverage from a measured zero and identifies partial scope', () => {
		const metric = { key: 'vulnerabilities', label: 'Findings', value: 0, covered_targets: 0 };
		const data = {
			...first,
			targets_total: 3,
			risk: { total: 0, targets_scanned: 0 },
			surface: [metric]
		};
		expect(baselineSummary(data).scope).toBe('1 of 3 targets');
		expect(baselineSummary(data).result).toBe('Web asset and vulnerability coverage unknown.');
		expect(baselineSummary({ ...data, surface: [{ ...metric, covered_targets: 1 }] }).result).toBe(
			'Initial scan · 0 open findings'
		);
	});
	it('reports findings from a cancelled or failed vulnerability scan as partial coverage', () => {
		const metric = { key: 'vulnerabilities', label: 'Findings', value: 1, covered_targets: 0 };
		const data = { ...first, targets_total: 2, targets_assessed: 2, surface: [metric] };
		const none = baselineSummary({ ...data, risk: { total: 0, targets_scanned: 0 } });
		expect([none.coverage, none.hasFindings]).toEqual(['none', false]);
		const cut = baselineSummary({ ...data, risk: { total: 1, targets_scanned: 1 } });
		expect([cut.coverage, cut.hasFindings, cut.measured]).toEqual(['partial', true, true]);
		expect(cut.result).toBe('Initial scan · 1 open finding');
		const mixed = baselineSummary({
			...data,
			surface: [{ ...metric, covered_targets: 1 }],
			risk: { total: 1, targets_scanned: 2 }
		});
		expect(mixed.coverage).toBe('partial');
		const done = baselineSummary({
			...data,
			surface: [{ ...metric, covered_targets: 1 }],
			risk: { total: 0, targets_scanned: 1 }
		});
		expect([done.coverage, done.hasFindings]).toEqual(['complete', false]);
	});
});
