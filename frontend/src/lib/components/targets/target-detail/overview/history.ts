import ScanLine from '@lucide/svelte/icons/scan-line';
import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
import { SURFACE, SurfaceDimension, type SurfaceSpec } from '$lib/config/surface';
import type { ScanRead } from '$lib/types/scan';
import type { TargetSummaryRead } from '$lib/types/target-summary';
import { compactCount, COMPACT_FROM_SHORT } from '$lib/utilities/numbers';
import {
	SCAN_STATUS_LABEL,
	SCAN_STATUS_PILL,
	isOpenStatus,
	scanStatusIcon
} from '$lib/utilities/scan-status';
import { plural } from '$lib/utilities/strings';

export const started = (s: ScanRead) => s.started_at ?? s.created_at;

export function previousRun(history: ScanRead[], scan: ScanRead) {
	if (
		scan.scope === 'focused' ||
		isOpenStatus(scan.status) ||
		scan.staged === false ||
		scan.is_first_scan
	)
		return;
	return history
		.slice(history.indexOf(scan) + 1)
		.find((s) => s.scope === scan.scope && !isOpenStatus(s.status) && s.staged !== false);
}

export function runCount(scan: ScanRead, spec: SurfaceSpec, summary: TargetSummaryRead | null) {
	const metric = summary?.surface.find((m) => m.key === spec.key && m.scan_id === scan.id);
	if (metric) return metric.covered ? metric.value : null;
	if (spec.key === SurfaceDimension.VULNERABILITIES && scan.findings) {
		if (!scan.findings.covered || (scan.findings.scan_id && scan.findings.scan_id !== scan.id))
			return null;
		return scan.vulnerabilities_found;
	}
	const value = scan[spec.countColumns[0]];
	return typeof value === 'number' && value > 0 ? value : null;
}

export function runEvent(scan: ScanRead, missed = 0) {
	const status = {
		icon: scanStatusIcon(scan.status),
		tone: SCAN_STATUS_PILL[scan.status],
		label: SCAN_STATUS_LABEL[scan.status],
		detail: ''
	};
	if (scan.status !== 'completed') return status;
	if (scan.scope === 'focused')
		return {
			icon: ScanLine,
			tone: 'bg-info/10 text-info',
			label: 'Rescan',
			detail: scan.recheck ? plural(scan.recheck.changed, 'asset') + ' changed' : 'Focused rescan'
		};

	const findings = scan.findings;
	if (
		findings?.covered &&
		(!findings.scan_id || findings.scan_id === scan.id) &&
		findings.critical
	) {
		const detail = plural(findings.critical, 'critical finding');
		return {
			icon: SURFACE[SurfaceDimension.VULNERABILITIES].icon,
			tone: 'bg-destructive/10 text-destructive',
			label: scan.is_first_scan
				? 'Baseline'
				: compactCount(findings.critical, COMPACT_FROM_SHORT) + ' critical',
			detail
		};
	}
	if (missed)
		return {
			icon: TriangleAlert,
			tone: 'bg-warning/10 text-warning',
			label: compactCount(missed) + ' missed',
			detail: plural(missed, 'host') + ' missed checks'
		};
	if (scan.is_first_scan) return { ...status, label: 'Baseline', detail: 'First scan' };
	return webChange(scan) ?? status;
}

export function webChange(scan: ScanRead) {
	if (scan.scope !== 'full' || scan.status !== 'completed' || scan.is_first_scan) return;
	const added = scan.new_subdomains;
	const gone = scan.gone_subdomains;
	if (added || gone)
		return {
			icon: SURFACE[SurfaceDimension.WEB_ASSETS].icon,
			tone: added ? 'bg-success/10 text-success' : 'bg-muted text-muted-foreground',
			label: added
				? '+' + compactCount(added, COMPACT_FROM_SHORT) + (added === 1 ? ' asset' : ' assets')
				: compactCount(gone ?? 0, COMPACT_FROM_SHORT) + ' not seen',
			detail: [
				added && plural(added, 'new web asset'),
				gone && plural(gone, added ? 'asset' : 'web asset') + ' not seen'
			]
				.filter(Boolean)
				.join(' · ')
		};
}
