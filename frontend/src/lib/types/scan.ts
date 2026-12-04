import type { HttpProtocol } from './scan-context';
import type { StageConfig } from './scan-engine';
import type { SourceIpFailure, SourceIpPhase, SourceIpState } from '$lib/config/source-ip';

export const SCAN_STATUSES = [
	'pending',
	'running',
	'paused',
	'completed',
	'failed',
	'cancelled'
] as const;
export type ScanStatus = (typeof SCAN_STATUSES)[number];

export const SCAN_ACTIVITY_STATUSES = [
	'pending',
	'running',
	'paused',
	'success',
	'partial',
	'failed',
	'skipped',
	'aborted'
] as const;
export type ScanActivityStatus = (typeof SCAN_ACTIVITY_STATUSES)[number];

export const ACTIVITY_TERMINAL_STATUSES: readonly ScanActivityStatus[] = [
	'success',
	'partial',
	'failed',
	'skipped',
	'aborted'
];

export const SCAN_COUNT_COLUMNS = {
	subdomains: 'subdomains_found',
	ips: 'ips_found',
	open_ports: 'open_ports_found',
	http_assets: 'http_assets_found',
	vulnerabilities: 'vulnerabilities_found',
	endpoints: 'endpoints_found',
	secrets: 'secrets_found'
} as const satisfies Record<string, keyof ScanRead>;

export const scanFoundNothing = (scan: ScanRead) =>
	Object.values(SCAN_COUNT_COLUMNS).every((c) => !scan[c]);

export interface StageFigure {
	key: string;
	value: number;
	label: string;
}

export interface ScanActivityRead {
	id: string;
	scan_id: string;
	name: string;
	title: string;
	status: ScanActivityStatus;
	error: string | null;
	result: Record<string, unknown>;
	figures: StageFigure[];
	started_at: string | null;
	completed_at: string | null;
	duration_seconds: number | null;
	created_at: string;
}

export interface ScanCommandRead {
	id: string;
	scan_id: string;
	activity_id: string | null;
	tool: string;
	command: string;
	status: ScanActivityStatus;
	return_code: number | null;
	error: string | null;
	duration_seconds: number | null;
	started_at: string;
	completed_at: string | null;
}

export interface ScanCommandDetail extends ScanCommandRead {
	output: string | null;
}

export const SCAN_SORT_KEYS = [
	'started',
	'duration',
	'status',
	'subdomains',
	'vulnerabilities'
] as const;
export type ScanSortKey = (typeof SCAN_SORT_KEYS)[number];

export type ScanSortDir = 'asc' | 'desc';

export const SCAN_TIME_RANGES = [
	{ key: 'all', label: 'All time', days: null },
	{ key: '24h', label: 'Last 24 hours', days: 1 },
	{ key: '7d', label: 'Last 7 days', days: 7 },
	{ key: '14d', label: 'Last 14 days', days: 14 },
	{ key: '30d', label: 'Last 30 days', days: 30 }
] as const;
export type ScanTimeRange = (typeof SCAN_TIME_RANGES)[number]['key'];

export interface ResolvedTransport {
	tool: string;
	rate: number | null;
	threads: number;
	timeout: number;
	retries: number;
}

export interface ResolvedScanConfig {
	target_value: string;
	target_type: string;
	headers: Record<string, string>;
	per_tool_rate_limits: Record<string, number>;
	global_rate_limit_ceiling: number | null;
	thread_multiplier: number;
	timeout_multiplier: number;
	stages: Record<string, StageConfig>;
	transports: Record<string, ResolvedTransport>;
	excluded_subdomains: string[];
	excluded_paths: string[];
	excluded_ips: string[];
	included_subdomains: string[];
	follow_redirects: boolean | null;
	http_protocol: HttpProtocol;
	intensity: string;
	seed_assets?: SeedAsset[];
	overrides?: StageOverrides;
}

export interface SeedAsset {
	kind: string;
	value: string;
	source?: string;
}

export type ScanScope = 'full' | 'focused';

export interface ScanRead {
	id: string;
	project_id: string;
	target_id: string;
	engine_id: string | null;
	engine_name: string;
	context_id: string | null;
	context_name: string | null;
	schedule_id: string | null;
	schedule_type: string | null;
	scope: ScanScope;
	parent_scan_id: string | null;
	run_group_id: string | null;
	seed_count: number;
	execution_config: ResolvedScanConfig;
	auth_summary: string;
	status: ScanStatus;
	subdomains_found: number;
	ips_found: number;
	open_ports_found: number;
	http_assets_found: number;
	vulnerabilities_found: number;
	endpoints_found: number;
	secrets_found: number;
	error: string | null;
	created_by: string;
	created_at: string;
	started_at: string | null;
	completed_at: string | null;
	paused_at: string | null;
	paused_seconds: number;
	duration_seconds: number | null;
	new_subdomains: number | null;
	gone_subdomains: number | null;
	prev_subdomains_found: number | null;
	is_first_scan: boolean | null;
	rescans: RescanSummary | null;
	recheck: RecheckTally | null;
	findings?: ScanFindings | null;
	web_assets_ok?: number | null;
	tags?: ScanTagSummary[];
	target_runs?: number | null;
	queue_position?: number | null;
	staged?: boolean | null;
	source_ip?: SourceIpRecord | null;
}

export interface SourceIpCheck {
	phase: SourceIpPhase;
	checked_at: string;
	proxied: boolean;
	ipv4: string | null;
	ipv6: string | null;
	failure: SourceIpFailure | null;
}

export interface SourceIpRecord {
	state: SourceIpState;
	checks: SourceIpCheck[];
}

export const MAX_SCAN_TAG_LENGTH = 50;

export interface ScanTagSummary {
	id: string;
	name: string;
}

export interface ScanTagRead extends ScanTagSummary {
	scan_count: number;
}

export interface ScanTagAssignment {
	scan_id: string;
	tags: ScanTagSummary[];
}

export interface ScanFindings {
	critical: number;
	high: number;
	medium: number;
	covered: boolean;
	scan_id?: string | null;
}

export interface ScanTrendPoint {
	scan_id: string;
	started_at: string;
	critical: number;
	high: number;
	medium: number;
}

export interface ScanTargetTrend {
	target_id: string;
	points: ScanTrendPoint[];
}

export interface ScanDay {
	day: string;
	runs: number;
	failed: number;
	critical: number;
	high: number;
	medium: number;
}

export interface ScanDaily {
	since: string;
	days: ScanDay[];
	window: ScanDay;
}

export type StageOverrides = Record<string, Record<string, unknown>>;

export interface ScanCreate {
	engine_id?: string | null;
	context_id?: string | null;
	target_id?: string | null;
	target_value?: string | null;
	overrides?: StageOverrides;
	intensity?: string | null;
	new_checks?: boolean | null;
	tags?: string[];
}

export const MAX_SCAN_BATCH = 500;

export interface ScanBatchCreate {
	engine_id?: string | null;
	context_id?: string | null;
	target_ids?: string[];
	target_values?: string[];
	overrides?: StageOverrides;
	intensity?: string | null;
	new_checks?: boolean | null;
	tags?: string[];
}

export const PREVIEW_TOOL_STATUSES = [
	'will_run',
	'skipped_disabled',
	'skipped_needs_key',
	'skipped_not_applicable',
	'skipped_no_input'
] as const;
export type PreviewToolStatus = (typeof PREVIEW_TOOL_STATUSES)[number];

export interface PreviewTool {
	capability: string;
	label: string;
	status: PreviewToolStatus;
	reason?: string | null;
	rate?: number | null;
	threads?: number | null;
	timeout?: number | null;
}

export interface PreviewPhase {
	phase: string;
	label: string;
	tools: PreviewTool[];
}

export interface PreviewSummary {
	auth_summary: string;
	custom_header_names: string[];
	rate_summary: string;
	thread_multiplier: number;
	timeout_multiplier: number;
	http_protocol: HttpProtocol;
	follow_redirects: boolean | null;
	proxy_name: string | null;
	excluded_subdomains_count: number;
	excluded_paths_count: number;
	excluded_ips_count: number;
	excluded_subdomains: string[];
	excluded_paths: string[];
	excluded_ips: string[];
	included_subdomains: string[];
	seed_count: number;
	estimated_duration_seconds: number;
	estimated_duration_human: string;
}

export interface ScanStatusCounts {
	pending: number;
	running: number;
	paused: number;
	completed: number;
	failed: number;
	cancelled: number;
}

export interface ScanFacet {
	name: string;
	count: number;
}

export interface RecheckFieldCount {
	field: string;
	label: string;
	dimension: string;
	up: number;
	down: number;
}

export interface RecheckTally {
	assets: number;
	changed: number;
	fields: RecheckFieldCount[];
}

export interface RescanSummary {
	total: number;
	running: number;
	failed: number;
}

export interface ScanCancelAll {
	cancelled: number;
}

export interface ScanStats {
	total: number;
	by_status: ScanStatusCounts;
	engines: ScanFacet[];
	tags: ScanFacet[];
}

export interface ScanPreview {
	target_id: string;
	target_value: string;
	target_type: string;
	engine_id: string | null;
	engine_name: string;
	context_id: string | null;
	context_name: string | null;
	phases: PreviewPhase[];
	summary: PreviewSummary;
	warnings: string[];
}
