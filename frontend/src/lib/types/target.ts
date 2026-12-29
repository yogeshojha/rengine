import { SURFACE, SurfaceDimension } from '$lib/config/surface';
import { TaskStatus } from './task-status';
import type { WhoisLookupType } from './whois';

export enum TargetType {
	DOMAIN = 'domain',
	IP = 'ip',
	IP_RANGE = 'ip_range',
	ASN = 'asn',
	URL = 'url'
}

export interface WhoisSummaryData {
	id: string;
	query_value: string;
	lookup_type: WhoisLookupType;
	name: string;
	registrant_name: string;
	registrant_email?: string;
	registrar_name: string;
	nameservers?: string[] | null;
	country: string;
	network_cidr: string;
	registration_date: string | null;
	expiration_date: string | null;
	queried_at: string;
	registrant_redacted: boolean;
}

export interface DnsSummaryData {
	id: string;
	host: string;
	status_code: string;
	cdn: boolean;
	cdn_name: string;
	queried_at: string;
	record_counts: Record<string, number>;
}

export interface BgpSummaryData {
	// ASN targets
	prefix_count: number | null;
	peer_count: number | null;
	announced: boolean | null;

	// IP / IP_RANGE targets
	asn: number | null;
	prefix: string | null;
	holder: string | null;

	queried_at: string;
}

export interface OrganizationSummary {
	id: string;
	name: string;
	slug: string;
}

export interface TagSummary {
	id: string;
	name: string;
	slug: string;
	color: string;
}

export interface TargetBase {
	target_value: string;
	display_name?: string | null;
}

export interface Target extends TargetBase {
	id: string;
	target_type: TargetType;
	project_id: string;
	created_at: string;
	updated_at: string;
	created_by: string;
	whois_status: TaskStatus;
	whois_error: string | null;
	whois_record_id: string | null;
	whois: WhoisSummaryData | null;
	bgp_status: TaskStatus;
	bgp: BgpSummaryData | null;
	dns_status: TaskStatus;
	dns_error: string | null;
	dns_lookup_id: string | null;
	dns: DnsSummaryData | null;
	infostealer_status: TaskStatus;
	infostealer_error: string | null;
	mobile_apps_status: TaskStatus;
	mobile_apps_error: string | null;
	organizations: OrganizationSummary[];
	tags: TagSummary[];
	seed_scans: boolean;
	new_checks: boolean;
	seed_count: number | null;
}

export type SeedKind = 'host' | 'address' | 'url';

export type EnrichmentKind = 'whois' | 'dns' | 'bgp' | 'infostealer' | 'mobile_apps';

export const ENRICHMENT_STATUS_FIELD = {
	whois: 'whois_status',
	dns: 'dns_status',
	bgp: 'bgp_status',
	infostealer: 'infostealer_status',
	mobile_apps: 'mobile_apps_status'
} as const satisfies Record<EnrichmentKind, keyof Target>;

export const HOSTNAME_TARGET_TYPES: readonly TargetType[] = [TargetType.DOMAIN, TargetType.URL];
export const NETWORK_TARGET_TYPES: readonly TargetType[] = [
	TargetType.IP,
	TargetType.IP_RANGE,
	TargetType.ASN
];
export const dnsApplies = (t: TargetType) => HOSTNAME_TARGET_TYPES.includes(t);
export const bgpApplies = (t: TargetType) => NETWORK_TARGET_TYPES.includes(t);
export const infostealerApplies = dnsApplies;
export const mobileAppsApplies = dnsApplies;

export const ENRICHMENT_KINDS: readonly {
	kind: EnrichmentKind;
	label: string;
	applies: (t: TargetType) => boolean;
}[] = [
	{ kind: 'whois', label: 'WHOIS', applies: () => true },
	{ kind: 'dns', label: 'DNS', applies: dnsApplies },
	{ kind: 'bgp', label: 'BGP', applies: bgpApplies },
	{ kind: 'infostealer', label: 'Infostealer', applies: infostealerApplies },
	{ kind: 'mobile_apps', label: 'Mobile apps', applies: mobileAppsApplies }
];

export const ENRICHMENT_LABELS = Object.fromEntries(
	ENRICHMENT_KINDS.map((e) => [e.kind, e.label])
) as Record<EnrichmentKind, string>;

export interface TargetSeed {
	id: string;
	kind: SeedKind;
	value: string;
	created_at: string;
}

export interface TargetSeedRejection {
	value: string;
	reason: string;
}

export interface TargetSeedResult {
	total: number;
	added: number;
	removed: number;
	rejected: TargetSeedRejection[];
}

export interface TargetCreate extends TargetBase {
	project_slug: string;
	organization_names?: string[];
	tag_names?: string[];
	seeds?: string[];
}

export interface TargetUpdate {
	display_name?: string | null;
	organization_names?: string[] | null;
	tag_names?: string[] | null;
	seed_scans?: boolean | null;
	new_checks?: boolean | null;
}

export interface TargetValidationRequest {
	target_value: string;
}

export interface TargetValidationResponse {
	valid: boolean;
	target_type: TargetType | null;
	error: string | null;
	target_value: string;
	target_id: string | null;
}

export interface TargetBulkCreateRequest {
	project_slug: string;
	targets: string[];
	organization_names?: string[];
	tag_names?: string[];
}

export interface TargetImportItem {
	target_value: string;
	tags?: string[];
	organizations?: string[];
	display_name?: string | null;
	seeds?: string[];
}

export interface TargetImportRequest {
	project_slug: string;
	targets: TargetImportItem[];
	organization_names?: string[];
	tag_names?: string[];
}

export interface TargetImportResult {
	target_value: string;
	success: boolean;
	target_type: TargetType | null;
	target_id: string | null;
	error: string | null;
	duplicate: boolean;
}

export interface TargetBulkCreateResponse {
	total: number;
	imported: number;
	failed: number;
	skipped_duplicates: number;
	results: TargetImportResult[];
}

export interface TargetPreviewItem {
	target_value: string;
	target_type?: TargetType | null;
	tags?: string[];
	organizations?: string[];
	display_name?: string | null;
	seeds?: string[];
	error?: string;
	/** Why a valid row is left out of the import: it repeats an earlier row or a target. */
	skipped?: string;
}

export interface EnrichmentRefreshResponse {
	target_id: string;
	enrichment_type: EnrichmentKind;
	status: string;
	message: string;
}

export const TARGET_TYPE_LABELS: Record<string, string> = {
	[TargetType.DOMAIN]: 'Domain',
	[TargetType.IP]: 'IP',
	[TargetType.IP_RANGE]: 'IP range',
	[TargetType.ASN]: 'ASN',
	[TargetType.URL]: 'URL'
};

export function formatTargetType(type: TargetType | string): string {
	return TARGET_TYPE_LABELS[type] ?? type;
}

const TARGET_TYPE_PLURALS: Record<string, string> = {
	[TargetType.DOMAIN]: 'Domains',
	[TargetType.IP]: 'IPs',
	[TargetType.IP_RANGE]: 'IP ranges',
	[TargetType.ASN]: 'ASNs',
	[TargetType.URL]: 'URLs'
};

export function formatTargetTypePlural(type: TargetType): string {
	return TARGET_TYPE_PLURALS[type] ?? `${formatTargetType(type)}s`;
}

export function targetAssetNoun(count = 2): string {
	const spec = SURFACE[SurfaceDimension.WEB_ASSETS];
	return count === 1 ? spec.noun : spec.nounPlural;
}
