import type { BriefingDay } from '$lib/types/dashboard';
import { topics } from '$lib/utilities/briefing';

export function dayRange(date: string, asOf: string) {
	return {
		start: date + 'T00:00:00Z',
		end: date === asOf.slice(0, 10) ? asOf : date + 'T23:59:59.999999Z'
	};
}

export function previousWeeks(days: BriefingDay[]) {
	// Exclude the partial current day from both seven-day periods.
	const recent = days.slice(-8, -1);
	const prior = days.slice(-15, -8);
	if (prior.length !== 7 || recent.length !== 7) return null;
	const summarize = (days: BriefingDay[]) => ({
		start: days[0].date,
		end: days[6].date,
		runs: days.reduce((n, d) => n + d.runs, 0),
		counts: topics.map((t) => days.reduce((n, d) => n + d[t].count, 0))
	});
	return { recent: summarize(recent), prior: summarize(prior) };
}

export function visitRange(previous: string | null, first: string, asOf: string) {
	if (
		!previous ||
		!Number.isFinite(Date.parse(previous)) ||
		Date.parse(previous) > Date.parse(asOf)
	)
		return null;
	const cutoff = first + 'T00:00:00Z';
	const clipped = Date.parse(previous) < Date.parse(cutoff);
	return { start: clipped ? cutoff : previous, end: asOf, clipped };
}
