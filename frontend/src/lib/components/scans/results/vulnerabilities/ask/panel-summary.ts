import { FactTone, Verdict } from '$lib/config/ask';
import { SEVERITY_ORDER, severityLabel } from '$lib/config/vulnerabilities';
import { formatCount } from '$lib/utilities/numbers';
import type { AskBrief, AskSubject } from '$lib/types/ask';

type SummaryContext = Pick<
	AskSubject,
	'findingCount' | 'highestSeverity' | 'findingSeverities' | 'fixedIn'
>;

// The brief is computed from saved observations. Don't infer a verdict from the question or the model's reply.
export function panelSummary(brief: AskBrief, subject: SummaryContext) {
	const { facts, verdict, label } = brief;
	const supporting = facts.find((f) => f.tone === FactTone.FOR);
	const caveat = facts.find((f) => f.tone === FactTone.AGAINST);
	const missing = facts.find((f) => f.tone === FactTone.UNKNOWN);
	const { findingCount, highestSeverity, findingSeverities, fixedIn } = subject;

	switch (verdict) {
		case Verdict.PROFILE: {
			const hasFindings = findingCount != null && findingCount > 0;
			const headline = hasFindings
				? `${formatCount(findingCount)} ${findingCount === 1 ? 'finding' : 'findings'} on this web asset`
				: (facts[0]?.label ?? 'No observations recorded');
			let badge = 'Web asset';
			if (hasFindings) {
				const levels = SEVERITY_ORDER.filter((level) => findingSeverities?.[level]);
				if (highestSeverity) badge = `${severityLabel(highestSeverity)} severity`;
				if (
					findingSeverities &&
					levels.length &&
					levels.reduce((sum, level) => sum + findingSeverities[level], 0) === findingCount
				) {
					badge = levels
						.map((level) => `${formatCount(findingSeverities[level])} ${level}`)
						.join(' · ');
				}
			}
			return {
				label: badge,
				headline,
				detail: (hasFindings ? facts.slice(0, 1) : facts.slice(1, 3))
					.map((f) => f.label)
					.join(' · '),
				warning: hasFindings
			};
		}
		case Verdict.INFERRED:
			return {
				label,
				headline: 'The reported version may be affected',
				detail: [
					fixedIn && `Fixed in ${fixedIn}.`,
					caveat?.label ?? 'A version match alone cannot confirm the patch status.'
				]
					.filter(Boolean)
					.join(' '),
				warning: true
			};
		case Verdict.UNCERTAIN:
		case Verdict.INSUFFICIENT:
			return {
				label,
				headline: caveat?.label ?? missing?.label ?? 'The scan did not record enough evidence',
				detail:
					caveat && missing
						? missing.label
						: 'Review the recorded evidence before deciding whether this applies.',
				warning: true
			};
		case Verdict.FALSE_POSITIVE:
			return {
				label,
				headline: 'Marked false positive in triage',
				detail: supporting?.label,
				warning: false
			};
		default:
			return {
				label,
				headline: supporting?.label ?? label,
				detail: caveat?.label ?? missing?.label,
				warning: false
			};
	}
}
