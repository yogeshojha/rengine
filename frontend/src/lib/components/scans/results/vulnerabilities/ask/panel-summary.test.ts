import { describe, expect, it } from 'vitest';
import { FactTone, Verdict } from '$lib/config/ask';
import type { AskBrief, AskFact } from '$lib/types/ask';
import { panelSummary } from './panel-summary';

function fact(tone: AskFact['tone'], label: string): AskFact {
	return { n: 1, tone, label, detail: null, lines: [], field: null };
}

function brief(verdict: AskBrief['verdict'], facts: AskFact[] = []): AskBrief {
	return {
		verdict,
		facts,
		label: verdict,
		available: false,
		starters: [],
		model: null,
		off_reason: null
	};
}

describe('Ask panel summary', () => {
	it('uses the record counts independently of how many facts were returned', () => {
		const summary = panelSummary(brief(Verdict.PROFILE, [fact(FactTone.FOR, 'Login page')]), {
			findingCount: 3,
			findingSeverities: { medium: 2, high: 1, critical: 0 }
		});
		expect(summary.label).toBe('1 high · 2 medium');
		expect(summary.headline).toBe('3 findings on this web asset');
		expect(summary.detail).toBe('Login page');
	});

	it('avoids a partial breakdown and uses the singular for one finding', () => {
		const summary = panelSummary(brief(Verdict.PROFILE), {
			findingCount: 1,
			highestSeverity: 'medium',
			findingSeverities: { medium: 2 }
		});
		expect(summary.label).toBe('Medium severity');
		expect(summary.headline).toBe('1 finding on this web asset');
	});

	it('does not turn missing counts or facts into a clean bill of health', () => {
		expect(panelSummary(brief(Verdict.PROFILE), {}).headline).toBe('No observations recorded');
		expect(panelSummary(brief(Verdict.INSUFFICIENT), {}).warning).toBe(true);
	});

	it('puts conflicting and missing evidence ahead of a positive signal', () => {
		const summary = panelSummary(
			brief(Verdict.UNCERTAIN, [
				fact(FactTone.FOR, 'Matched'),
				fact(FactTone.AGAINST, 'Check matches on status alone'),
				fact(FactTone.UNKNOWN, 'Response not stored')
			]),
			{}
		);
		expect(summary.headline).toBe('Check matches on status alone');
		expect(summary.detail).toBe('Response not stored');
	});

	it('qualifies inferred software matches and includes a known fix', () => {
		const summary = panelSummary(
			brief(Verdict.INFERRED, [fact(FactTone.AGAINST, 'Possible backport')]),
			{ fixedIn: '4.8.4' }
		);
		expect(summary.headline).toContain('may be affected');
		expect(summary.detail).toContain('Fixed in 4.8.4');
		expect(summary.detail).toContain('Possible backport');
	});
});
