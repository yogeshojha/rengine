import { describe, it, expect } from 'vitest';
import type { TargetSummaryRead } from '$lib/types/target-summary';
import { riskHeadline, targetReview, type BriefingData } from './briefing';

const summary = {
	target_id: 'target',
	latest_scan: { id: 'latest' },
	risk: {
		scan_id: 'risk',
		total: 10,
		observed_at: '2026-12-01',
		by_severity: [
			{ severity: 'high', count: 5 },
			{ severity: 'critical', count: 1 }
		]
	},
	sensitive_services: 2,
	surface: [
		{ key: 'services', scan_id: 'service', covered: true, observed_at: '2026-11-14' },
		{
			key: 'web_assets',
			scan_id: 'web',
			covered: true,
			observed_at: '2026-11-30',
			added: 3,
			gone: 5
		}
	]
} as TargetSummaryRead;
const data: BriefingData = { summary, detail: null, cloud: null, certs: null, vulns: null };

describe('target briefing', () => {
	it('orders urgency independently of the API severity order', () => {
		expect(riskHeadline(summary)).toBe('1 critical finding');
		expect(riskHeadline({ ...summary, risk: { ...summary.risk, scan_id: null } })).toBeNull();
	});
	it('links each observation to the run that collected it', () => {
		const rows = targetReview({
			...data,
			certs: [{ key: 'week', label: '7 days', count: 9, query: 'cert:week' }],
			vulns: { targets_dropped: 3, top_findings: [] }
		});
		expect(rows.map((r) => [r.observed, r.href])).toEqual([
			['2026-12-01', '/scans/risk'],
			['2026-11-14', '/scans/service?tab=services&svc_q=is%3Asensitive'],
			['2026-11-30', '/scans/web?tab=web-assets&q=cert%3Aweek'],
			['2026-11-30', '/scans/web?tab=web-assets&q=is%3Anew']
		]);
	});
	it('does not interpret a change in totals as new assets or link unscanned services', () => {
		expect(
			targetReview({
				...data,
				summary: {
					...summary,
					surface: summary.surface.map((m) => ({
						...m,
						covered: m.key !== 'services',
						added: null,
						delta: 3
					}))
				}
			})
		).toEqual([]);
	});
	it('uses target inventory dates and keeps a report from another target out', () => {
		const items = targetReview({
			...data,
			detail: {
				mobile_apps: { new: 2, ios: 1, android: 1, checked_at: '2026-12-15' }
			} as BriefingData['detail'],
			cloud: { target_id: 'other', open_count: 4, covered: true } as BriefingData['cloud']
		});
		expect(items.find((i) => i.area === 'Mobile')).toMatchObject({
			href: '/targets/target?tab=mobile-apps',
			observed: '2026-12-15'
		});
		expect(items.some((i) => i.area === 'Cloud')).toBe(false);
	});
	it('keeps changes and failed coverage distinct even when they share a destination', () => {
		const rows = targetReview({
			...data,
			detail: {
				infostealer: null,
				mobile_apps: {
					checked_at: '2026-12-20',
					new: 1,
					hosts_failed: 3,
					hosts_checked: 10,
					ios: 2,
					android: 4,
					not_production: 0,
					total: 6
				}
			}
		});
		const mobile = rows.filter((r) => r.area === 'Mobile');
		expect(mobile.map((r) => r.group)).toEqual(['Changes', 'Coverage']);
		expect(mobile[0].href).toBe(mobile[1].href);
	});
});
