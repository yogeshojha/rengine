import type { BriefingDay, BriefingRun } from '$lib/types/dashboard';
import { ROUTES } from '$lib/config/routes';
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

export function story(day: BriefingDay, topic: Topic, names: Map<string, string>) {
	const { count, targets, examples } = day[topic];
	const scope = plural(targets, 'target');
	const hosts = [...new Set(examples.map((e) => names.get(e.target_id)).filter(Boolean))];
	const where =
		targets <= 2 && hosts.length === targets && hosts.join().length < 65
			? hosts.join(' and ')
			: scope;
	if (topic === 'coverage') {
		const reasons = [
			day.failed && day.failed + ' failed',
			day.cancelled && day.cancelled + ' cancelled',
			day.skipped && day.skipped + ' with vulnerability checks skipped'
		].filter(Boolean);
		return {
			title: 'Incomplete coverage for ' + scope,
			body: reasons.join(' · ') + '. Check the run history before relying on these results.'
		};
	}
	if (topic === 'web_assets') {
		return {
			title:
				count === 1
					? 'New web asset on ' + where
					: plural(count, 'new web asset') + ' across ' + scope,
			body:
				count === 1
					? 'Check who owns this asset and whether it should be publicly accessible.'
					: 'Confirm who owns these assets and whether each one should be publicly accessible.'
		};
	}
	const title = day.critical_title?.trim();
	if (title && title.length <= 85)
		return {
			title,
			body:
				plural(count, 'critical finding') +
				(targets === 1 ? ' on ' : ' across ') +
				where +
				'. Review the affected hosts and confirm impact.'
		};
	return {
		title: plural(count, 'critical finding') + (targets === 1 ? ' on ' : ' across ') + scope,
		body:
			where === scope
				? 'Review the affected hosts and confirm impact.'
				: 'First seen on ' + where + '. Review the affected hosts and confirm impact.'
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
			failed: 'Scan failed',
			cancelled: 'Scan cancelled',
			skipped: 'Vulnerability checks skipped'
		}[run.reason];
	return label(topic, run.count);
}
