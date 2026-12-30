import {
	CheckState,
	FindingGroup,
	FindingState,
	Observation,
	PRESENT_STATES
} from '$lib/config/timeline';
import { severityRank } from '$lib/config/vulnerabilities';
import { evidenceRank } from '$lib/config/evidence';
import type {
	CheckRow,
	FindingLifespan,
	FindingTimelineResult,
	TimelineScan
} from '$lib/types/timeline';
import type { VulnerabilityRead, ScanVulnerabilities } from '$lib/utilities/vulns';
import type { ScanRead } from '$lib/types/scan';

export const WINDOW = 5;
export const PREVIEW_LIMIT = 100;
export const PAGE_SIZE = 5;

export const NEW_TEMPLATE = 'New template';

export type ReviewReason =
	| 'Returned'
	| typeof NEW_TEMPLATE
	| 'Wider impact'
	| 'Listed in KEV'
	| 'First seen'
	| 'Seen again'
	| 'Baseline'
	| 'Observed';
export interface ReviewRow {
	finding: VulnerabilityRead;
	history?: FindingLifespan;
	reason: ReviewReason;
	spread?: { previous: number; current: number };
}

export function spreadOf(check: CheckRow) {
	const [previous, current] = check.cells.slice(-2);
	if (
		previous?.state !== CheckState.TESTED ||
		current?.state !== CheckState.TESTED ||
		!previous.hosts ||
		current.hosts <= previous.hosts
	)
		return;
	return { previous: previous.hosts, current: current.hosts };
}

export const visible = (life: FindingLifespan) => life.group !== FindingGroup.SET_ASIDE;

export function reviewRow(
	finding: VulnerabilityRead,
	baseline: boolean,
	history?: FindingLifespan,
	check?: CheckRow
): ReviewRow {
	const spread = check && spreadOf(check);
	let reason: ReviewReason = 'Observed';
	if (history?.state === FindingState.REGRESSED && history.returned_scan_id === finding.scan_id)
		reason = 'Returned';
	else if (!baseline && check?.library_scan_id === finding.scan_id) reason = NEW_TEMPLATE;
	else if (spread) reason = 'Wider impact';
	else if (finding.is_kev) reason = 'Listed in KEV';
	else if (baseline) reason = 'Baseline';
	else if (history?.is_new ?? finding.is_new) reason = 'First seen';
	else if (history && PRESENT_STATES.includes(history.cells.at(-2)?.state ?? FindingState.UNSEEN))
		reason = 'Seen again';
	return { finding, history, reason, spread };
}

export function isPriority(row: ReviewRow) {
	return (
		severityRank(row.finding.severity) < 2 ||
		row.finding.is_kev ||
		row.reason === 'Returned' ||
		!!row.spread
	);
}

export function priorityOrder(a: ReviewRow, b: ReviewRow) {
	return (
		severityRank(a.finding.severity) - severityRank(b.finding.severity) ||
		Number(b.reason === 'Returned') - Number(a.reason === 'Returned') ||
		Number(b.finding.is_kev) - Number(a.finding.is_kev) ||
		Number(!!b.spread) - Number(!!a.spread) ||
		evidenceRank(b.finding.evidence) - evidenceRank(a.finding.evidence) ||
		Number(b.finding.is_new) - Number(a.finding.is_new) ||
		(b.history?.open_days ?? 0) - (a.history?.open_days ?? 0) ||
		a.finding.template_name.localeCompare(b.finding.template_name)
	);
}

export function completePair(scans: TimelineScan[], scanId: string) {
	return (
		scans.at(-1)?.id === scanId &&
		scans.length >= 2 &&
		scans.slice(-2).every((s) => s.status === 'completed' && s.observation === Observation.OBSERVED)
	);
}

// A timeline also includes historical, fixed and set-aside fingerprints.
// Reconcile only the last two runs, and never scale a partial page into a total.
export function transitions(
	result: FindingTimelineResult | null,
	scanId: string,
	expected?: number
) {
	if (
		!result ||
		result.error ||
		result.total !== result.items.length ||
		!completePair(result.scans, scanId)
	)
		return null;
	const groups = {
		first: [] as FindingLifespan[],
		returned: [] as FindingLifespan[],
		again: [] as FindingLifespan[],
		clean: [] as FindingLifespan[],
		untested: [] as FindingLifespan[],
		other: [] as FindingLifespan[]
	};
	for (const life of result.items.filter(visible)) {
		const before = life.cells.at(-2)?.state;
		if (
			!before ||
			life.cells.length !== result.scans.length ||
			life.cells.at(-1)?.state !== life.state
		)
			return null;
		const seen = PRESENT_STATES.includes(before);
		if (PRESENT_STATES.includes(life.state)) {
			if (life.finding.scan_id !== scanId) return null;
			if (seen) groups.again.push(life);
			else if (life.state === FindingState.REGRESSED) groups.returned.push(life);
			else if (life.is_new) groups.first.push(life);
			else groups.other.push(life);
		} else if (seen) {
			if (life.state === FindingState.FIXED) groups.clean.push(life);
			else groups.untested.push(life);
		}
	}
	const current =
		groups.first.length + groups.again.length + groups.returned.length + groups.other.length;
	if (expected != null && current !== expected) return null;
	if (!current && !groups.clean.length && !groups.untested.length) return null;
	return groups;
}
export type Transitions = NonNullable<ReturnType<typeof transitions>>;

export function scanHistory(history: ScanRead[], scan: ScanRead) {
	const time = (r: ScanRead) => Date.parse(r.started_at ?? r.created_at);
	return [
		...history.filter(
			(s) =>
				s.id !== scan.id &&
				s.target_id === scan.target_id &&
				s.project_id === scan.project_id &&
				s.staged !== false &&
				s.scope === scan.scope &&
				s.status === 'completed' &&
				time(s) < time(scan)
		),
		scan
	]
		.sort((a, b) => time(a) - time(b))
		.slice(-12);
}

export function previewScope(rows: VulnerabilityRead[]) {
	const page = rows.slice(0, PREVIEW_LIMIT);
	return { ids: page.map((r) => r.id), templates: [...new Set(page.map((r) => r.template_id))] };
}

export function gaps(v: ScanVulnerabilities | null) {
	const missed = new Map<string, Set<string>>();
	for (const group of v?.coverage ?? [])
		for (const { host, reason } of group.hosts_dropped) {
			if (!host) continue;
			const reasons = missed.get(host) ?? new Set<string>();
			reasons.add(reason?.replaceAll('_', ' ') || 'Reason unavailable');
			missed.set(host, reasons);
		}
	return [...missed].map(([host, reasons]) => ({ host, reason: [...reasons].join(' · ') }));
}
