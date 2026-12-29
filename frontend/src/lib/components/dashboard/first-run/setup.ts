import { SurfaceDimension as Dim } from '$lib/config/surface';
import type { DashboardOverview } from '$lib/types/dashboard';
import type { ScanStatus } from '$lib/types/scan';
import { plural } from '$lib/utilities/strings';

type Progress = Pick<
	DashboardOverview,
	'targets_total' | 'runs_completed' | 'targets_assessed' | 'targets'
>;
const active = ['running', 'pending', 'paused'] as const;

type RunSnapshot = { overviewAt: number; liveAt: number; statuses: ScanStatus[] };

export function setupStage(data: Progress, scoped: boolean, runs?: RunSnapshot) {
	// Filtering an established dashboard down to one unassessed target is not onboarding.
	if (scoped) return 'dashboard';
	if (!data.targets_total) return 'empty';
	if (data.runs_completed > data.targets_assessed) return 'dashboard';
	if (data.runs_completed) return 'baseline';
	// The header and dashboard poll independently. Compare request times, not arrival order.
	const statuses = new Set(
		runs && runs.liveAt > runs.overviewAt && runs.statuses.length
			? runs.statuses
			: data.targets.map((t) => t.last_status)
	);
	for (const status of active) if (statuses.has(status)) return status;
	const latest = data.targets.reduce<Progress['targets'][number] | null>(
		(best, t) =>
			t.last_at && (!best?.last_at || Date.parse(t.last_at) > Date.parse(best.last_at)) ? t : best,
		null
	);
	if (latest?.last_status === 'failed' || latest?.last_status === 'cancelled')
		return latest.last_status;
	return 'inventory';
}

export type SetupStage = Exclude<ReturnType<typeof setupStage>, 'dashboard'>;

export function baselineSummary(
	data: Pick<DashboardOverview, 'surface' | 'targets_assessed' | 'targets_total'> & {
		risk: { total: number; targets_scanned: number };
	}
) {
	const metric = (key: Dim) => data.surface.find((m) => m.key === key);
	const web = metric(Dim.WEB_ASSETS);
	const findings = metric(Dim.VULNERABILITIES);
	const completed = findings?.covered_targets ?? 0;
	const reached = Math.max(completed, data.risk.targets_scanned);
	const coverage: 'none' | 'partial' | 'complete' =
		!reached && !data.risk.total
			? 'none'
			: completed && completed >= reached
				? 'complete'
				: 'partial';
	const facts = [];
	if (web?.covered_targets) facts.push(plural(web.value, 'web asset'));
	if (coverage !== 'none') facts.push(plural(data.risk.total, 'open finding'));
	const scope =
		data.targets_assessed === data.targets_total
			? plural(data.targets_total, 'target')
			: data.targets_assessed + ' of ' + plural(data.targets_total, 'target');
	const result = facts.length
		? 'Initial scan · ' + facts.join(' and ')
		: 'Web asset and vulnerability coverage unknown.';
	return {
		scope,
		result,
		measured: coverage !== 'none' || data.surface.some((m) => m.covered_targets > 0),
		hasFindings: data.risk.total > 0,
		coverage
	};
}
