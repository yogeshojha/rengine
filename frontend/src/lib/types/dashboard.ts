import type { ScanStatus } from './scan';
import type { EstateSignal } from './estate';
import type { SeverityCount } from '$lib/utilities/vulns';
import type { ActivityKind, ActivityTone, QueueTier } from '$lib/config/dashboard';
import { windows } from '$lib/config/windows';

export const DASHBOARD_WINDOWS = windows('7d', '14d', '30d');
export type DashboardWindow = (typeof DASHBOARD_WINDOWS)[number]['key'];
export const DEFAULT_DASHBOARD_WINDOW: DashboardWindow = '7d';
export const windowDays = (w: DashboardWindow) =>
	DASHBOARD_WINDOWS.find((x) => x.key === w)?.days ?? 7;
// calendar-day buckets the sliding window touches
export const bucketsSince = <T extends { date: string }>(days: T[], since: string): T[] =>
	days.filter((d) => d.date >= since.slice(0, 10));
export const DASHBOARD_SLICES = ['window', 'ipFacets', 'surfaceRisk', 'discovery'] as const;
export type DashboardSlice = (typeof DASHBOARD_SLICES)[number];

export const DASHBOARD_SLICE_LABELS: Record<DashboardSlice, string> = {
	ipFacets: 'IP geography',
	discovery: 'Asset discovery inbox',
	surfaceRisk: 'Targets by open findings',
	window: 'Window totals'
};

export interface TakeoverCandidate {
	name: string;
	target_id: string;
	cname: string;
	provider: string;
	last_seen: string;
}

export interface TakeoverSignal {
	count: number;
	items: TakeoverCandidate[];
}

export interface SpoofableDomain {
	target_id: string;
	target_value: string;
	zone: string;
	reason: string;
	check: string;
}

export interface SpoofableSignal {
	count: number;
	items: SpoofableDomain[];
}

export interface StaleTarget {
	target_id: string;
	target_value: string;
	target_type: string;
	last_scanned_at: string | null;
}

export interface DashboardSignals {
	takeover: TakeoverSignal;
	spoofable: SpoofableSignal;
}

export interface DashboardTargetCount {
	target_id: string;
	target_value: string;
	scan_id: string;
	count: number;
}

export interface ExpiringTarget {
	target_id: string;
	target_value: string;
	expires_at: string;
}

export interface DashboardSurfaceMetric {
	covered_targets: number;
	key: string;
	label: string;
	value: number;
}

export interface DashboardEvidenceCell {
	severity: string;
	evidence: string;
	count: number;
}

export interface DashboardFinding {
	id: string;
	scan_id: string;
	target_id: string;
	target_value: string;
	template_id: string;
	name: string;
	severity: string;
	host: string | null;
	matched_at: string;
	host_count: number;
	finding_count: number;
	latest_at: string | null;
	is_kev: boolean;
	is_new: boolean;
	cve_ids: string[];
	epss_score: number | null;
	cvss_score: number | null;
	discovered_at: string;
	evidence: string | null;
	tier: QueueTier;
	replays: number;
}

export interface DashboardRisk {
	review_groups: number;
	review_findings: number;
	total: number;
	actionable: number;
	kev: number;
	ransomware: number;
	overdue: number;
	newly_exploited: number;
	new_in_window: number;
	suppressed: number;
	targets_affected: number;
	targets_scanned: number;
	by_severity: SeverityCount[];
	evidence: DashboardEvidenceCell[];
	tiers: Record<QueueTier, number>;
	queue: DashboardFinding[];
}

export interface DashboardExposureBand {
	key: string;
	label: string;
	count: number;
	targets: number;
	query: string;
}

export interface DashboardExposedService {
	key: string;
	label: string;
	service_class: string;
	sensitive: boolean;
	count: number;
	query: string;
	targets: DashboardTargetCount[];
}

export interface DashboardExposure {
	services: number;
	addresses: number;
	targets: number;
	sensitive: number;
	sensitive_targets: number;
	bands: DashboardExposureBand[];
	top: DashboardExposedService[];
}

export interface DashboardCertSignal {
	query: string;
}

export interface DashboardCertBucket {
	key: string;
	label: string;
	count: number;
	query: string;
}

export interface DashboardCerts {
	deadlines: { target_id: string; name: string; expires_at: string }[];
	deadlines_total: number;
	expired: DashboardCertSignal;
	expiring: DashboardCertSignal;
	buckets: DashboardCertBucket[];
}

export interface DashboardChangeRow {
	target_id: string;
	target_value: string;
	target_type: string;
	runs: number;
	last_scan_id: string;
	last_status: ScanStatus;
	last_at: string;
	new: Record<string, number>;
	first: string[];
	gone_web_assets: number;
}

export interface DashboardDay {
	date: string;
	runs: number;
	failed: number;
	outcomes: Record<string, number>;
	new: Record<string, number>;
	retired: Record<string, number>;
	total: Record<string, number>;
	findings: Record<string, number>;
}

export interface DashboardTargetRow {
	last_at: string | null;
	last_status: ScanStatus | null;
	last_completed_id: string | null;
	id: string;
	value: string;
	monitored: boolean;
}

export interface DashboardReadiness {
	worker_online: boolean;
	worker_concurrency: number | null;
	checks_ready: boolean;
	checks_total: number;
}

export interface BriefingRun {
	scan_id: string;
	target_id: string;
	at: string;
	count: number;
	reason: 'failed' | 'cancelled' | 'skipped' | null;
}

export interface BriefingGroup {
	count: number;
	targets: number;
	runs: number;
	examples: BriefingRun[];
}

export interface BriefingDay {
	date: string;
	runs: number;
	critical: BriefingGroup;
	web_assets: BriefingGroup;
	coverage: BriefingGroup;
	critical_title: string | null;
	failed: number;
	cancelled: number;
	skipped: number;
}

export interface DashboardOverview {
	runs_completed: number;
	targets_assessed: number;
	briefing: BriefingDay[];
	expiring_total: number;
	generated_at: string;
	window: DashboardWindow;
	since: string;
	first_run: boolean;
	targets_total: number;
	targets_scanned: number;
	targets_never_scanned: number;
	targets_stale: number;
	targets_monitored: number;
	runs_total: number;
	runs_in_window: number;
	failed_in_window: number;
	outcomes_in_window: Record<string, number>;
	retired_in_window: Record<string, number>;
	surface: DashboardSurfaceMetric[];
	answering_hosts: number;
	risk: DashboardRisk;
	signals: DashboardSignals;
	stale: StaleTarget[];
	expiring: ExpiringTarget[];
	exposure: DashboardExposure;
	certs: DashboardCerts;
	changes: DashboardChangeRow[];
	daily: DashboardDay[];
	targets: DashboardTargetRow[];
}

export interface DashboardWindowCount {
	key: string;
	query: string;
	count: number;
	capped: boolean;
}

export interface DashboardWindowCounts {
	window: DashboardWindow;
	since: string;
	new: DashboardWindowCount[];
	findings: Record<string, number>;
	targets_with_new_web_assets: number;
}

export interface SurfaceRiskTarget {
	target_id: string;
	target_value: string;
	target_type: string;
	names: number;
	live: number;
	findings: number;
	actionable: number;
	act: number;
	kev: number;
	by_severity: Record<string, number>;
	scan_id: string | null;
	scan_status: ScanStatus | null;
	last_at: string | null;
}

export interface DashboardSurfaceRisk {
	targets_total: number;
	scanned: number;
	live: number;
	findings: number;
	actionable: number;
	act: number;
	rows: SurfaceRiskTarget[];
}

export interface SurfaceRiskFilters {
	targetIds?: string[];
	organizationId?: string | null;
	tagId?: string | null;
}

export interface DashboardDiscoverySource {
	observed_at: string | null;
	target_id: string;
	target_value: string;
}

export interface DashboardDiscoveredDomain {
	strength: number;
	domain: string;
	signals: EstateSignal[];
	sources: DashboardDiscoverySource[];
}

export interface DashboardDiscovery {
	untracked: number;
	domains: DashboardDiscoveredDomain[];
}

// fronting split of resolving web assets
export const HOSTING_QUERIES = {
	resolved: 'is:resolved',
	edge: 'is:cdn',
	cloud: 'is:cloud',
	direct: 'is:resolved and not is:cdn and not is:cloud'
} as const;

export interface HostingSplit {
	resolved: number;
	edge: number;
	cloud: number;
	direct: number;
	capped: Record<string, boolean>;
}

export interface DashboardEvent {
	at: string;
	kind: ActivityKind;
	label: string;
	title: string;
	detail: string | null;
	tone: ActivityTone;
	scan_id: string | null;
	watch_id: string | null;
	platform: string | null;
	handle: string | null;
}

export interface DashboardActivity {
	window: DashboardWindow;
	events: DashboardEvent[];
}

export interface DashboardDayKinds {
	date: string;
	kinds: Record<string, number>;
}

export interface DashboardWatchAlert {
	watch_id: string;
	name: string;
	program_name: string;
	at: string;
}

export interface DashboardLadderStep {
	state: string;
	label: string;
	count: number;
}

export interface DashboardWatches {
	total: number;
	daily: DashboardDayKinds[];
	ladder: DashboardLadderStep[];
	latest_alert: DashboardWatchAlert | null;
	stream_running: boolean;
	stream_certificates: number | null;
	last_certificate_at: string | null;
}

export interface DashboardBrowsing {
	connectors: number;
	browsed: number;
	unseen: number;
	new_params: number;
	flagged: number;
	last_seen_at: string | null;
	daily: DashboardDayKinds[];
}

export interface DashboardPrograms {
	window: DashboardWindow;
	since: string;
	programs_total: number;
	by_platform: Record<string, number>;
	events_in_window: Record<string, number>;
	events_daily: DashboardDayKinds[];
	watches: DashboardWatches;
	browsing: DashboardBrowsing;
}

export type ReviewAction = 'claim' | 'release' | 'review' | 'reopen';
export interface ReviewEvent {
	revision: number;
	id: string;
	finding_id: string;
	actor: string | null;
	owner: string | null;
	owner_id: string | null;
	action: ReviewAction;
	reviewed: boolean;
	finding_count: number;
	host_count: number;
	latest_at: string;
	created_at: string;
}
