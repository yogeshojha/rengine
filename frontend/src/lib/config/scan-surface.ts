// mirrors shared/definitions/scan_surface.py

export enum SurfaceClass {
	ROOT = 'root',
	NAME = 'name',
	SERVICE = 'service',
	BASE = 'base',
	REQUEST = 'request'
}

export const SURFACE_CLASS_LABELS: Record<string, string> = {
	[SurfaceClass.ROOT]: 'Site root',
	[SurfaceClass.NAME]: 'Hostname',
	[SurfaceClass.SERVICE]: 'Network service',
	[SurfaceClass.BASE]: 'Directory',
	[SurfaceClass.REQUEST]: 'Request'
};

export enum DropReason {
	OUT_OF_SCOPE = 'out_of_scope',
	DUPLICATE_SPELLING = 'duplicate_spelling',
	COVERED_BY_ORIGIN = 'covered_by_origin',
	NO_ANSWER = 'no_answer',
	CANARY_MATCH = 'canary_match',
	CDN_EDGE = 'cdn_edge',
	BUDGET = 'budget',
	OVER_CAP = 'over_cap',
	TOO_LONG = 'too_long'
}

export const DROP_REASON_LABELS: Record<string, string> = {
	[DropReason.OUT_OF_SCOPE]: 'Excluded by the scan context',
	[DropReason.DUPLICATE_SPELLING]: 'Same target, another spelling',
	[DropReason.COVERED_BY_ORIGIN]: 'Covered by an equivalent web asset',
	[DropReason.NO_ANSWER]: 'Did not answer',
	[DropReason.CANARY_MATCH]: 'Answers like a missing page',
	[DropReason.CDN_EDGE]: 'CDN edge address, not the origin',
	[DropReason.BUDGET]: 'Not reached within the time budget',
	[DropReason.OVER_CAP]: 'Over the target budget',
	[DropReason.TOO_LONG]: 'URL over the length limit'
};

export enum ClusterSignal {
	ADDRESS = 'address',
	CERTIFICATE = 'certificate',
	BODY = 'body',
	SHAPE = 'shape',
	STATUS = 'status',
	TITLE = 'title',
	CANARY = 'canary',
	FAVICON = 'favicon'
}

export const CLUSTER_SIGNAL_LABELS: Record<string, string> = {
	[ClusterSignal.ADDRESS]: 'Same address',
	[ClusterSignal.CERTIFICATE]: 'Same certificate',
	[ClusterSignal.BODY]: 'Same body',
	[ClusterSignal.SHAPE]: 'Same response shape',
	[ClusterSignal.STATUS]: 'Same status',
	[ClusterSignal.TITLE]: 'Same title',
	[ClusterSignal.CANARY]: 'Same missing-page answer',
	[ClusterSignal.FAVICON]: 'Same favicon'
};

export enum Tier {
	ONE_REQUEST = 'one_request',
	UNIVERSAL = 'universal',
	MATCHED = 'matched',
	BLIND = 'blind',
	OAST = 'oast',
	DEEP = 'deep',
	SERVICES = 'services',
	NAMES = 'names',
	REPLAY = 'replay',
	DAST = 'dast',
	BASES = 'bases'
}

export const TIER_ORDER: string[] = [
	Tier.ONE_REQUEST,
	Tier.UNIVERSAL,
	Tier.SERVICES,
	Tier.NAMES,
	Tier.MATCHED,
	Tier.BLIND,
	Tier.OAST,
	Tier.DEEP,
	Tier.REPLAY,
	Tier.DAST,
	Tier.BASES
];

export const TIER_LABELS: Record<string, string> = {
	[Tier.ONE_REQUEST]: 'Common path templates',
	[Tier.UNIVERSAL]: 'General web templates',
	[Tier.MATCHED]: 'Templates for detected software',
	[Tier.BLIND]: 'Priority software templates',
	[Tier.OAST]: 'Out-of-band templates',
	[Tier.DEEP]: 'Other software templates',
	[Tier.SERVICES]: 'TLS and network templates',
	[Tier.NAMES]: 'DNS templates',
	[Tier.REPLAY]: 'Confirmation on equivalent web assets',
	[Tier.DAST]: 'Fuzzing',
	[Tier.BASES]: 'Directory exposure templates'
};

export const TIER_HELP: Record<string, string> = {
	[Tier.ONE_REQUEST]: 'Tests common paths on each web asset.',
	[Tier.UNIVERSAL]: 'Tests one web asset per origin without requiring a software match.',
	[Tier.BLIND]:
		'Prioritizes known exploited vulnerabilities and higher severities within the remaining time.',
	[Tier.OAST]: 'Requires a callback server.',
	[Tier.DEEP]: 'Runs last. Excluded from origin coverage.',
	[Tier.SERVICES]: 'Tests certificates and protocols on open ports.',
	[Tier.NAMES]: 'Tests DNS records for resolved names.',
	[Tier.REPLAY]: 'Retests a finding on each equivalent web asset.',
	[Tier.DAST]: 'Parameter fuzzing on discovered requests.',
	[Tier.BASES]: 'Tests discovered directories for exposed files and data.'
};

export enum SurfaceState {
	PLANNED = 'planned',
	SCANNED = 'scanned',
	PARTIAL = 'partial',
	COVERED = 'covered',
	NOT_SCANNED = 'not_scanned'
}

export const SURFACE_STATE_LABELS: Record<string, string> = {
	[SurfaceState.PLANNED]: 'Planned',
	[SurfaceState.SCANNED]: 'Scanned',
	[SurfaceState.PARTIAL]: 'Partly scanned',
	[SurfaceState.COVERED]: 'Covered by an equivalent web asset',
	[SurfaceState.NOT_SCANNED]: 'Not scanned'
};

export function tierOutcome(stamp: string | undefined): string | null {
	if (!stamp) return null;
	return stamp.split('@', 1)[0] || null;
}
