import { Capability, InstanceMode, type CapabilityKey } from '$lib/config/capabilities';
import { Feature } from '$lib/config/features';
import type { SkeletonShape } from '$lib/components/skeleton/shapes';

export const DASHBOARD_ROWS = [
	'estate',
	'findings',
	'programs',
	'posture',
	'scanning',
	'composition'
] as const;
export type DashboardRow = (typeof DASHBOARD_ROWS)[number];

export const DASHBOARD_ROW_LABELS: Record<DashboardRow, string> = {
	estate: 'Estate',
	findings: 'Findings',
	programs: 'Programs',
	posture: 'Posture',
	scanning: 'Scanning',
	composition: 'Composition'
};

export interface DashboardWidgetSpec {
	id: string;
	label: string;
	row: DashboardRow;
	modes: InstanceMode[];
	capability?: CapabilityKey;
	feature?: Feature;
	skeleton: SkeletonShape;
}

const BOTH = [InstanceMode.BugBounty, InstanceMode.Corporate];
const BB = [InstanceMode.BugBounty];
const CORP = [InstanceMode.Corporate];

export const DASHBOARD_WIDGETS: DashboardWidgetSpec[] = [
	{ id: 'metrics', label: 'Summary cards', row: 'estate', modes: BOTH, skeleton: 'meters' },
	{ id: 'distribution', label: 'Open findings', row: 'findings', modes: BOTH, skeleton: 'donut' },
	{ id: 'briefing', label: 'Daily briefing', row: 'estate', modes: BOTH, skeleton: 'list' },
	{ id: 'monitoring', label: 'Monitoring health', row: 'estate', modes: BOTH, skeleton: 'meters' },
	{
		id: 'remediation',
		label: 'Remediation progress',
		row: 'findings',
		modes: BOTH,
		skeleton: 'bars'
	},
	{
		id: 'discovery',
		label: 'Asset discovery inbox',
		row: 'posture',
		modes: CORP,
		skeleton: 'list'
	},
	{ id: 'deadlines', label: 'Upcoming expirations', row: 'posture', modes: CORP, skeleton: 'list' },
	{
		id: 'surface-risk',
		label: 'Targets by open findings',
		row: 'estate',
		modes: BOTH,
		skeleton: 'bars'
	},
	{ id: 'inventory', label: 'Asset inventory', row: 'estate', modes: BOTH, skeleton: 'list' },
	{ id: 'changes', label: 'Surface changes', row: 'estate', modes: BOTH, skeleton: 'bars' },
	{ id: 'geo', label: 'IP geography', row: 'estate', modes: BOTH, skeleton: 'map' },
	{ id: 'board', label: 'Review queue', row: 'findings', modes: BOTH, skeleton: 'board' },
	{
		id: 'findings-trend',
		label: 'Findings by severity',
		row: 'findings',
		modes: BOTH,
		skeleton: 'bars'
	},
	{ id: 'exploitation', label: 'Exploitation', row: 'findings', modes: BOTH, skeleton: 'bars' },
	{ id: 'evidence', label: 'Evidence', row: 'findings', modes: BOTH, skeleton: 'list' },
	{ id: 'exposures', label: 'Exposures', row: 'findings', modes: BOTH, skeleton: 'ranked' },
	{
		id: 'programs',
		label: 'Bug bounty updates',
		row: 'programs',
		modes: BB,
		capability: Capability.BOUNTY_PROGRAMS,
		feature: Feature.BOUNTY_HUB,
		skeleton: 'bars'
	},
	{
		id: 'watches',
		label: 'Watched programs',
		row: 'programs',
		modes: BB,
		capability: Capability.PROGRAM_WATCHES,
		feature: Feature.BOUNTY_HUB,
		skeleton: 'bars'
	},
	{ id: 'connectors', label: 'Browsing', row: 'programs', modes: BB, skeleton: 'bars' },
	{ id: 'certs', label: 'Certificates', row: 'posture', modes: CORP, skeleton: 'meters' },
	{ id: 'hygiene', label: 'Web hygiene', row: 'posture', modes: CORP, skeleton: 'meters' },
	{
		id: 'domain-posture',
		label: 'Domain posture',
		row: 'posture',
		modes: CORP,
		skeleton: 'meters'
	},
	{ id: 'ownership', label: 'Ownership', row: 'posture', modes: CORP, skeleton: 'list' },
	{ id: 'runs', label: 'Scan activity', row: 'scanning', modes: BOTH, skeleton: 'bars' },
	{ id: 'software', label: 'Software CVEs', row: 'scanning', modes: BOTH, skeleton: 'ranked' },
	{ id: 'services', label: 'Services', row: 'composition', modes: BOTH, skeleton: 'donut' },
	{ id: 'tech', label: 'Technology', row: 'composition', modes: BOTH, skeleton: 'ranked' },
	{ id: 'ai', label: 'AI services', row: 'composition', modes: BOTH, skeleton: 'ranked' },
	{ id: 'hosting', label: 'Hosting', row: 'composition', modes: BOTH, skeleton: 'ranked' },
	{
		id: 'shared',
		label: 'Shared across targets',
		row: 'composition',
		modes: BOTH,
		skeleton: 'ranked'
	},
	{ id: 'activity', label: 'Activity', row: 'composition', modes: BOTH, skeleton: 'list' }
];

export const widgetSpec = (id: string) => DASHBOARD_WIDGETS.find((w) => w.id === id);

export function widgetAvailable(
	spec: DashboardWidgetSpec,
	capabilities: string[],
	features: readonly string[] = []
): boolean {
	if (spec.feature && !features.includes(spec.feature)) return false;
	return !spec.capability || capabilities.includes(spec.capability);
}

export function widgetDefaultOn(spec: DashboardWidgetSpec, mode: InstanceMode): boolean {
	return spec.modes.includes(mode);
}

// The shared catalog also describes cells used on target pages.
// Only these rows appear on the dashboard and in its layout controls.
export const OVERVIEW_ROWS = [
	['programs'],
	['board', 'geo'],
	['activity', 'inventory'],
	['changes', 'distribution'],
	['surface-risk'],
	['remediation', 'monitoring'],
	['deadlines', 'discovery']
] as const;
export const OVERVIEW_WIDGETS = ['briefing', 'metrics', ...OVERVIEW_ROWS.flat()] as const;
