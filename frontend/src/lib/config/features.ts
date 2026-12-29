import { Capability, modeHas, type CapabilityKey } from '$lib/config/capabilities';

export const Feature = {
	SCANS: 'scans',
	SCAN_SETUP: 'scan_setup',
	TRIPWIRES: 'tripwires',
	TARGETS: 'targets',
	TRIAGE: 'triage',
	DELETE: 'delete',
	SECRETS: 'secrets',
	REPORTING: 'reporting',
	ISSUES: 'issues',
	BURP: 'burp',
	AI: 'ai',
	TOOLBOX: 'toolbox',
	BOUNTY_HUB: 'bounty_hub',
	REMOTE_CONTROL: 'remote_control',
	API_ACCESS: 'api_access'
} as const;
export type Feature = (typeof Feature)[keyof typeof Feature];

export const FeatureGroup = {
	SCANS: 'scans',
	RESULTS: 'results',
	OUTPUT: 'output',
	TOOLS: 'tools',
	INSTANCE: 'instance'
} as const;
export type FeatureGroup = (typeof FeatureGroup)[keyof typeof FeatureGroup];

export const FEATURE_GROUPS: readonly { key: FeatureGroup; label: string }[] = [
	{ key: FeatureGroup.SCANS, label: 'Scans' },
	{ key: FeatureGroup.RESULTS, label: 'Results' },
	{ key: FeatureGroup.OUTPUT, label: 'Output' },
	{ key: FeatureGroup.TOOLS, label: 'Tools' },
	{ key: FeatureGroup.INSTANCE, label: 'Instance' }
];

export interface FeatureSpec {
	key: Feature;
	label: string;
	help: string;
	group: FeatureGroup;
	capability: CapabilityKey | null;
	default: boolean;
}

export const FEATURES: readonly FeatureSpec[] = [
	{
		key: Feature.SCANS,
		label: 'Scanning',
		help: 'Start, rescan, pause, resume and cancel scans. Run schedules and active toolbox lookups.',
		group: FeatureGroup.SCANS,
		capability: null,
		default: true
	},
	{
		key: Feature.SCAN_SETUP,
		label: 'Scan setup',
		help: 'Create, edit and delete engines, contexts and schedules.',
		group: FeatureGroup.SCANS,
		capability: null,
		default: true
	},
	{
		key: Feature.TRIPWIRES,
		label: 'Tripwire editing',
		help: 'Create, edit and delete tripwires.',
		group: FeatureGroup.SCANS,
		capability: null,
		default: true
	},
	{
		key: Feature.TARGETS,
		label: 'Target editing',
		help: 'Add, import and edit targets, seeds, tags and organizations. Refresh lookups.',
		group: FeatureGroup.RESULTS,
		capability: null,
		default: true
	},
	{
		key: Feature.TRIAGE,
		label: 'Triage',
		help: 'Triage findings, review lookalikes, cloud storage, candidate targets and exposures, and write notes.',
		group: FeatureGroup.RESULTS,
		capability: null,
		default: true
	},
	{
		key: Feature.DELETE,
		label: 'Deletion',
		help: 'Delete scans, targets, seeds and result rows.',
		group: FeatureGroup.RESULTS,
		capability: null,
		default: true
	},
	{
		key: Feature.SECRETS,
		label: 'Secret values',
		help: 'Read extracted secret values in tables, sheets, exports and reports.',
		group: FeatureGroup.RESULTS,
		capability: null,
		default: true
	},
	{
		key: Feature.REPORTING,
		label: 'Reporting',
		help: 'Exports, reports and report templates.',
		group: FeatureGroup.OUTPUT,
		capability: null,
		default: true
	},
	{
		key: Feature.ISSUES,
		label: 'Issue filing',
		help: 'File, retry and unlink tracker issues.',
		group: FeatureGroup.OUTPUT,
		capability: null,
		default: true
	},
	{
		key: Feature.BURP,
		label: 'Burp Suite',
		help: 'Send stored requests to Burp Suite.',
		group: FeatureGroup.OUTPUT,
		capability: null,
		default: true
	},
	{
		key: Feature.AI,
		label: 'AI',
		help: 'Ask, Investigate, report summaries, exposure review and rule suggestions.',
		group: FeatureGroup.TOOLS,
		capability: null,
		default: false
	},
	{
		key: Feature.TOOLBOX,
		label: 'Toolbox',
		help: 'Toolbox lookups and reverse WHOIS, IP and nameserver searches.',
		group: FeatureGroup.TOOLS,
		capability: null,
		default: true
	},
	{
		key: Feature.BOUNTY_HUB,
		label: 'Bounty Hub',
		help: 'Programs, earnings, imports and program watches.',
		group: FeatureGroup.INSTANCE,
		capability: Capability.BOUNTY_PROGRAMS,
		default: false
	},
	{
		key: Feature.REMOTE_CONTROL,
		label: 'Remote control',
		help: 'Commands from a paired chat.',
		group: FeatureGroup.INSTANCE,
		capability: null,
		default: false
	},
	{
		key: Feature.API_ACCESS,
		label: 'API access',
		help: 'Access keys for the API.',
		group: FeatureGroup.INSTANCE,
		capability: null,
		default: true
	}
];

export const DEFAULT_FEATURES: readonly Feature[] = FEATURES.filter((f) => f.default).map(
	(f) => f.key
);

export const SECRETS_MASKED = 'Secret values are masked for this account.';
export const EVERY_FEATURE_HELD = 'Administrators hold every feature.';
export const FEATURES_GRANTED_BY = 'An administrator grants features.';

/** The features a program watch is created and edited with. */
export const WATCH_FEATURES: readonly Feature[] = [Feature.SCANS, Feature.TARGETS];

const BY_KEY = new Map<string, FeatureSpec>(FEATURES.map((f) => [f.key, f]));

export function featureLabel(feature: Feature): string {
	return BY_KEY.get(feature)?.label ?? feature;
}

export function notGranted(label: string): string {
	return `${label} is not granted to this account.`;
}

export function notGrantedTo(label: string, subject: string): string {
	return `${label} is not granted to ${subject}.`;
}

/** The features the instance mode offers, in display order. */
export function offeredFeatures(mode: string | null | undefined): FeatureSpec[] {
	return FEATURES.filter((f) => f.capability === null || modeHas(mode, f.capability));
}

/** Known features alone, once each, in display order. */
export function normalizeFeatures(values: readonly string[] | null | undefined): Feature[] {
	const held = new Set(values ?? []);
	return FEATURES.filter((f) => held.has(f.key)).map((f) => f.key);
}

interface FeatureHolder {
	effective_features?: readonly string[];
}

export function holdsFeature(user: FeatureHolder | null | undefined, feature: Feature): boolean {
	return !!user?.effective_features?.includes(feature);
}

interface FeatureGrantee {
	is_superuser: boolean;
	features?: readonly string[] | null;
}

export type FeatureGrant =
	| { kind: 'all' }
	| { kind: 'none' }
	| { kind: 'some'; held: number; total: number };

export const FEATURE_GRANT_LABELS = { all: 'All', none: 'None' } as const;

/** The stored grant of a user against the offered features. */
export function featureGrant(user: FeatureGrantee, offered: readonly FeatureSpec[]): FeatureGrant {
	if (user.is_superuser) return { kind: 'all' };
	const stored = new Set(user.features ?? []);
	const held = offered.filter((f) => stored.has(f.key)).length;
	if (held === 0) return { kind: 'none' };
	if (held === offered.length) return { kind: 'all' };
	return { kind: 'some', held, total: offered.length };
}

export function grantLabel(grant: FeatureGrant): string {
	if (grant.kind === 'some') return `${grant.held} of ${grant.total}`;
	return FEATURE_GRANT_LABELS[grant.kind];
}

export function grants(user: FeatureGrantee, feature: Feature): boolean {
	return user.is_superuser || !!user.features?.includes(feature);
}

export function keysRefused(username: string): string {
	return `${notGrantedTo(featureLabel(Feature.API_ACCESS), username)} API access keys cannot be used.`;
}

export const REMOTE_CONTROL_NOT_GRANTED = `${featureLabel(Feature.REMOTE_CONTROL)} not granted`;

/** The selection with its offered part replaced by `next`. */
export function withOffered(
	selected: readonly string[],
	offered: readonly FeatureSpec[],
	next: readonly string[]
): Feature[] {
	const offer = new Set<string>(offered.map((f) => f.key));
	return normalizeFeatures([
		...selected.filter((k) => !offer.has(k)),
		...next.filter((k) => offer.has(k))
	]);
}

export function countOffered(selected: readonly string[], offered: readonly FeatureSpec[]): number {
	const held = new Set(selected);
	return offered.filter((f) => held.has(f.key)).length;
}

export function sameFeatures(a: readonly string[], b: readonly string[]): boolean {
	const left = normalizeFeatures(a);
	const right = normalizeFeatures(b);
	return left.length === right.length && left.every((k, i) => k === right[i]);
}

export function featureLabels(features: readonly string[] | null | undefined): string[] {
	return normalizeFeatures(features).map(featureLabel);
}

export function accessSummary(
	projects: number,
	totalProjects: number,
	features: number,
	totalFeatures: number,
	username: string
): string {
	const counts = [`${features} of ${totalFeatures} features`];
	if (totalProjects > 0) counts.unshift(`${projects} of ${totalProjects} projects`);
	return `${counts.join(', ')}. Open sessions of ${username} are signed out on save.`;
}
