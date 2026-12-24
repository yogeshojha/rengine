import { describe, expect, it } from 'vitest';
import type { BriefingDay } from '$lib/types/dashboard';
import {
	describeRun,
	evidenceLink,
	nextBriefing,
	quietBriefing,
	topics,
	story,
	storyId
} from './briefing';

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
	it('resumes the latest unfinished day and returns to today when caught up', () => {
		const later = { ...day, date: '2026-12-22' };
		const quiet = {
			...day,
			date: '2026-12-23',
			critical: { ...day.critical, count: 0 },
			coverage: { ...day.coverage, count: 0 },
			web_assets: { ...day.web_assets, count: 0 }
		};
		const days = [day, later, quiet];
		const read = topics.map((t) => storyId(later, t));
		expect(nextBriefing(days, read.slice(0, 2))).toEqual({ index: 1, unread: 1 });
		expect(nextBriefing(days, read)).toEqual({ index: 0, unread: 3 });
		read.push(...topics.map((t) => storyId(day, t)));
		expect(nextBriefing(days, read)).toEqual({ index: 2, unread: 0 });
		expect(nextBriefing([...days, { ...quiet, critical: day.critical }], read)).toEqual({
			index: 3,
			unread: 1
		});
	});
	it('uses the server totals even when only one example is available', () => {
		expect(story(day, 'web_assets', new Map())).toEqual({
			title: '90 new web assets discovered across 23 targets',
			body: 'Verify asset ownership and intended public exposure.'
		});
		expect(story(day, 'coverage', new Map())).toEqual({
			title: '4 targets have incomplete assessment coverage',
			body: '3 assessments failed, 1 was cancelled and 1 skipped vulnerability checks. Review affected targets to restore coverage.'
		});
	});
	it.each([
		[1, 0, 0, '1 assessment failed'],
		[0, 1, 0, '1 assessment was cancelled'],
		[0, 2, 0, '2 assessments were cancelled'],
		[0, 0, 1, '1 assessment skipped vulnerability checks'],
		[3, 0, 2, '3 assessments failed and 2 skipped vulnerability checks']
	] as const)(
		'describes coverage gaps for one target (%i failed, %i cancelled, %i skipped)',
		(failed, cancelled, skipped, summary) => {
			const count = failed + cancelled + skipped;
			const coverage = { ...day.coverage, count, runs: count, targets: 1 };
			const text = story({ ...day, coverage, failed, cancelled, skipped }, 'coverage', new Map());
			expect(text.title).toBe('1 target has incomplete assessment coverage');
			expect(text.body).toBe(summary + '. Review affected targets to restore coverage.');
		}
	);
	it('names the target for a single new asset', () => {
		const web_assets = { count: 1, targets: 1, runs: 1, examples: [{ ...run, count: 1 }] };
		const names = new Map([['target-1', 'example.test']]);
		expect(story({ ...day, web_assets }, 'web_assets', names).title).toBe(
			'New web asset discovered on example.test'
		);
	});
	it('distinguishes missing assessments from completed assessments with no changes', () => {
		expect(quietBriefing(0, 'today')).toBe('No assessments completed today.');
		expect(quietBriefing(0, 'on this day')).toBe('No assessments completed on this day.');
		expect(quietBriefing(0, 'during this period')).toBe(
			'No assessments completed during this period.'
		);
		expect(quietBriefing(1, 'today')).toBe(
			'No new critical findings, coverage gaps or web assets in 1 assessment.'
		);
	});
	it('only attributes a shared title and complete target list', () => {
		const names = new Map([['target-1', 'example.test']]);
		expect(story(day, 'critical', names).title).toBe(day.critical_title);
		expect(story(day, 'critical', names).body).toBe(
			'4 critical findings on example.test. Validate exposure and assess business impact.'
		);
		const mixed = { ...day, critical_title: null, critical: { ...day.critical, targets: 2 } };
		expect(story(mixed, 'critical', names).title).toBe('4 critical findings across 2 targets');
		expect(story(mixed, 'critical', names).body).toBe(
			'Validate exposure and assess business impact.'
		);
		expect(story({ ...day, critical_title: null }, 'critical', names).body).toBe(
			'First observed on example.test. Validate exposure and assess business impact.'
		);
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
