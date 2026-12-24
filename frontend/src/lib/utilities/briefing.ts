import type { BriefingDay, BriefingRun } from '$lib/types/dashboard';
import { ROUTES } from '$lib/config/routes';
import { formatCount } from './numbers';
import { plural } from './strings';

export const topics = ['critical', 'coverage', 'web_assets'] as const;
export type Topic = (typeof topics)[number];

export function nextBriefing(days: BriefingDay[], read: readonly string[]) {
	const seen = new Set(read);
	for (let index = days.length - 1; index >= 0; index--) {
		const day = days[index];
		const unread = topics.filter((t) => day[t].count && !seen.has(storyId(day, t)));
		if (unread.length) return { index, unread: unread.length };
	}
	return { index: days.length - 1, unread: 0 };
}

export function storyId(day: BriefingDay, topic: Topic) {
	const group = day[topic];
	// Only a revision marker is saved. Names, scan IDs and finding text stay out of storage.
	return [
		day.date,
		topic,
		group.count,
		group.runs,
		group.targets,
		group.examples[0]?.at,
		...(topic === 'coverage' ? [day.failed, day.cancelled, day.skipped] : [])
	].join('/');
}

export function label(topic: Topic, count: number) {
	return plural(
		count,
		{ critical: 'new critical finding', coverage: 'coverage gap', web_assets: 'new web asset' }[
			topic
		]
	);
}

const reasonList = new Intl.ListFormat('en-GB', { type: 'conjunction' });

function coverageSummary({ failed, cancelled, skipped }: BriefingDay) {
	const reasons: string[] = [];
	const subject = (n: number) => (reasons.length ? formatCount(n) : plural(n, 'assessment'));
	if (failed) reasons.push(subject(failed) + ' failed');
	if (cancelled)
		reasons.push(subject(cancelled) + (cancelled === 1 ? ' was' : ' were') + ' cancelled');
	if (skipped) reasons.push(subject(skipped) + ' skipped vulnerability checks');
	return reasonList.format(reasons);
}

export function quietBriefing(runs: number, when: 'today' | 'on this day' | 'during this period') {
	if (!runs) return 'No assessments completed ' + when + '.';
	return (
		'No new critical findings, coverage gaps or web assets in ' + plural(runs, 'assessment') + '.'
	);
}

export function story(day: BriefingDay, topic: Topic, names: Map<string, string>) {
	const { count, targets, examples } = day[topic];
	const scope = plural(targets, 'target');
	if (topic === 'coverage') {
		return {
			title: scope + (targets === 1 ? ' has' : ' have') + ' incomplete assessment coverage',
			body: coverageSummary(day) + '. Review affected targets to restore coverage.'
		};
	}

	const hosts = [...new Set(examples.map((e) => names.get(e.target_id)).filter(Boolean))];
	const where =
		targets <= 2 && hosts.length === targets && hosts.join().length < 65
			? hosts.join(' and ')
			: scope;
	const location = targets === 1 ? ' on ' : ' across ';
	if (topic === 'web_assets') {
		const assets = count === 1 ? 'New web asset' : plural(count, 'new web asset');
		return {
			title: assets + ' discovered' + location + (targets === 1 ? where : scope),
			body: 'Verify asset ownership and intended public exposure.'
		};
	}

	const title = day.critical_title?.trim();
	const findings = plural(count, 'critical finding') + location;
	const action = 'Validate exposure and assess business impact.';
	if (title && title.length <= 85) {
		return { title, body: findings + where + '. ' + action };
	}
	return {
		title: findings + scope,
		body: where === scope ? action : 'First observed on ' + where + '. ' + action
	};
}

export function evidenceLink(topic: Topic, run: BriefingRun) {
	if (topic === 'coverage') return ROUTES.scan(run.scan_id);
	if (topic === 'web_assets') return ROUTES.scanTab(run.scan_id, 'web-assets');
	return ROUTES.scanTab(run.scan_id, 'vulnerabilities', {
		vuln_q: 'severity=critical',
		vuln_view: 'findings'
	});
}

export function describeRun(topic: Topic, run: BriefingRun) {
	if (run.reason)
		return {
			failed: 'Assessment failed',
			cancelled: 'Assessment cancelled',
			skipped: 'Vulnerability checks skipped'
		}[run.reason];
	return label(topic, run.count);
}
