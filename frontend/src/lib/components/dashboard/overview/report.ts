import type { Snippet } from 'svelte';
import { SurfaceDimension as Dim } from '$lib/config/surface';
import { QueueTier } from '$lib/config/dashboard';
import { Severity, SEVERITY_ORDER } from '$lib/config/vulnerabilities';
import { csvCell } from '$lib/utilities/csv';
import { downloadBlob } from '$lib/utilities/download';
import type {
	DashboardFinding,
	ReviewEvent,
	DashboardOverview,
	DashboardSurfaceRisk,
	DashboardDay
} from '$lib/types/dashboard';

export type WidgetHeading = Snippet<[description: string, tools?: Snippet]>;

export const tones: Record<string, string> = {
	[Severity.CRITICAL]: 'var(--crit)',
	[Severity.HIGH]: 'var(--hi)',
	[Severity.MEDIUM]: 'var(--med)',
	[Severity.LOW]: 'var(--mint)',
	[Severity.INFO]: 'var(--sky)',
	[Severity.UNKNOWN]: 'var(--mut)'
};

export function currentReview(
	f: Pick<DashboardFinding, 'id' | 'finding_count' | 'host_count' | 'latest_at' | 'discovered_at'>,
	event?: Pick<
		ReviewEvent,
		'finding_id' | 'reviewed' | 'finding_count' | 'host_count' | 'latest_at'
	>
) {
	return (
		!!event?.reviewed &&
		event.finding_id === f.id &&
		event.finding_count === f.finding_count &&
		event.host_count === f.host_count &&
		event.latest_at === (f.latest_at ?? f.discovered_at)
	);
}

export function needsReview(finding: DashboardFinding) {
	return (
		finding.severity === Severity.CRITICAL ||
		finding.severity === Severity.HIGH ||
		finding.tier === QueueTier.Act
	);
}

export function spark(values: number[]) {
	const peak = Math.max(1, ...values);
	const points = values.map((n, i) => [
		2 + (i * 96) / Math.max(1, values.length - 1),
		39 - (34 * n) / peak
	]);
	const path = points
		.map(([x, y], i) => {
			if (!i) return 'M' + x + ',' + y;
			const [prev, h] = points[i - 1];
			const mid = (x + prev) / 2;
			return 'C' + mid + ',' + h + ' ' + mid + ',' + y + ' ' + x + ',' + y;
		})
		.join(' ');
	return { points, path };
}

export function targetRows(overview: DashboardOverview, risk: DashboardSurfaceRisk | null) {
	const byId = new Map(risk?.rows.map((r) => [r.target_id, r]));
	const changed = new Map(overview.changes.map((c) => [c.target_id, c]));
	return overview.targets
		.map((t) => {
			const r = byId.get(t.id),
				delta = changed.get(t.id);
			const recent = t.last_at && Date.parse(t.last_at) >= Date.parse(overview.since);
			return {
				...t,
				counts: r?.by_severity ?? {},
				findings: r?.findings ?? null,
				assets: r?.names ?? null,
				fresh: delta ? (delta.new[Dim.VULNERABILITIES] ?? 0) : recent ? null : 0
			};
		})
		.sort((a, b) => (b.findings ?? -1) - (a.findings ?? -1) || a.value.localeCompare(b.value));
}
export function exportReport(overview: DashboardOverview, rows: ReturnType<typeof targetRows>) {
	const data = [
		[
			'Target',
			'Open findings',
			...SEVERITY_ORDER,
			'Web assets',
			'New findings (' + overview.window + ')',
			'Scheduled',
			'As of'
		],
		...rows.map((t) => [
			t.value,
			t.findings,
			...SEVERITY_ORDER.map((k) => (t.findings === null ? null : (t.counts[k] ?? 0))),
			t.assets,
			t.fresh,
			t.monitored ? 'Yes' : 'No',
			overview.generated_at
		])
	];
	downloadBlob(
		'attack-surface-' + overview.generated_at.slice(0, 10) + '.csv',
		data.map((row) => row.map((v) => csvCell(String(v ?? ''))).join(',')).join('\r\n'),
		'text/csv;charset=utf-8'
	);
}

export type ChartView = { date: string | null; hidden: string[] };
export const chartView = (): ChartView => ({ date: null, hidden: [] });

export function changeSeries(days: DashboardDay[], dimension: Dim) {
	const findings = dimension === Dim.VULNERABILITIES;
	const endpoints = dimension === Dim.ENDPOINTS;
	return [
		{
			name: findings ? 'New findings' : endpoints ? 'New endpoints' : 'Added',
			color: findings ? 'var(--crit)' : endpoints ? 'var(--mint)' : 'var(--sky)',
			values: days.map((d) => d.new[dimension] ?? 0)
		},
		{
			name: findings ? 'Critical' : 'Retired',
			color: findings ? 'var(--med)' : 'var(--mid)',
			values: days.map((d) => (findings ? (d.findings.critical ?? 0) : (d.retired[dimension] ?? 0)))
		}
	];
}
