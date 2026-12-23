import { describe, expect, it } from 'vitest';
import type { BriefingDay } from '$lib/types/dashboard';
import { describeRun, evidenceLink, story, storyId } from './briefing';

const run = {
	at: '2026-12-21T05:10:00Z',
	scan_id: 'scan-1',
	target_id: 'target-1',
	count: 4,
	reason: null
};
const day: BriefingDay = {
	date: '2026-12-21',
	runs: 11,
	failed: 3,
	cancelled: 1,
	skipped: 1,
	critical_title: 'Restricted report visible',
	critical: { count: 4, targets: 1, runs: 1, examples: [run] },
	coverage: { count: 5, targets: 4, runs: 5, examples: [{ ...run, count: 1, reason: 'skipped' }] },
	web_assets: { count: 90, targets: 23, runs: 34, examples: [run] }
};

describe('daily briefing', () => {
	it('uses the server totals even when only one example is available', () => {
		expect(story(day, 'web_assets', new Map()).title).toBe('90 new web assets across 23 targets');
		const text = story(day, 'coverage', new Map());
		expect(text.title).toContain('4 targets');
		expect(text.body).toContain('3 failed');
		expect(text.body).toContain('1 cancelled');
	});
	it('only attributes a shared title and complete target list', () => {
		const names = new Map([['target-1', 'example.test']]);
		expect(story(day, 'critical', names).title).toBe(day.critical_title);
		expect(story(day, 'critical', names).body).toContain('example.test');
		const mixed = { ...day, critical_title: null, critical: { ...day.critical, targets: 2 } };
		expect(story(mixed, 'critical', names).title).toBe('4 critical findings across 2 targets');
		expect(story(mixed, 'critical', names).body).not.toContain('example.test');
	});
	it('invalidates read progress by date, topic and changed totals without storing evidence', () => {
		const id = storyId(day, 'critical');
		expect(id).not.toContain(run.scan_id);
		expect(id).not.toContain(run.target_id);
		expect(id).not.toContain(day.critical_title);
		expect(id).not.toBe(storyId({ ...day, date: '2026-12-22' }, 'critical'));
		expect(id).not.toBe(storyId(day, 'coverage'));
		expect(id).not.toBe(storyId({ ...day, critical: { ...day.critical, count: 5 } }, 'critical'));
	});
	it('links to the originating scan and identifies skipped checks', () => {
		expect(evidenceLink('coverage', run)).toBe('/scans/scan-1');
		expect(evidenceLink('critical', run)).toContain('vuln_q=severity%3Dcritical');
		expect(evidenceLink('web_assets', run)).toContain('tab=web-assets');
		expect(describeRun('coverage', day.coverage.examples[0])).toBe('Vulnerability checks skipped');
	});
});
