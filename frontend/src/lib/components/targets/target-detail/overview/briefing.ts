import { ROUTES } from '$lib/config/routes';
import { SURFACE, SurfaceDimension } from '$lib/config/surface';
import { CLOUD_STORAGE_TAB } from '$lib/config/cloud-storage';
import { MOBILE_APPS_TAB } from '$lib/config/mobile-apps';
import { Severity, severityLabel } from '$lib/config/vulnerabilities';
import type { TargetSummaryRead } from '$lib/types/target-summary';
import type { TargetDetailRead } from '$lib/types/target-detail';
import type { CloudBucketSummary } from '$lib/types/cloud-storage';
import type { DashboardCertBucket } from '$lib/types/dashboard';
import type { ScanVulnerabilities } from '$lib/utilities/vulns';
import { plural } from '$lib/utilities/strings';
import { quoted } from '$lib/utilities/query-lexer';

const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
const SERVICES = SURFACE[SurfaceDimension.SERVICES];
const FINDINGS = SURFACE[SurfaceDimension.VULNERABILITIES];

export interface BriefingData {
	summary: TargetSummaryRead;
	detail: Pick<TargetDetailRead, 'mobile_apps' | 'infostealer'> | null;
	vulns: Pick<ScanVulnerabilities, 'top_findings' | 'targets_dropped'> | null;
	cloud: Pick<CloudBucketSummary, 'target_id' | 'covered' | 'open_count' | 'observed_at'> | null;
	certs: DashboardCertBucket[] | null;
}

export interface TargetReviewItem {
	group: 'Exposure' | 'Changes' | 'Coverage';
	area: string;
	tone: 'critical' | 'high' | 'warning' | 'info';
	title: string;
	detail: string;
	reason: string;
	observed: string | null;
	href: string;
}

export function riskHeadline(summary: TargetSummaryRead) {
	const { risk } = summary;
	if (!risk.scan_id) return null;
	for (const level of [Severity.CRITICAL, Severity.HIGH]) {
		const count = risk.by_severity.find((s) => s.severity === level)?.count;
		if (count) return plural(count, level + ' finding');
	}
	return risk.total ? plural(risk.total, 'open finding') : null;
}

// Target dimensions can come from different runs. Keep the date and link together.
export function targetReview({
	summary,
	detail,
	vulns,
	cloud,
	certs
}: BriefingData): TargetReviewItem[] {
	const { risk, target_id, surface, sensitive_services } = summary;
	const web = surface.find((m) => m.key === WEB.key && m.covered);
	const services = surface.find((m) => m.key === SERVICES.key && m.covered);
	const rows: TargetReviewItem[] = [];
	if (risk.scan_id) {
		const id = risk.scan_id;
		const findings = (query: string) =>
			ROUTES.scanTab(id, FINDINGS.tab, { [FINDINGS.queryParam]: query });
		for (const f of vulns?.top_findings.slice(0, 3) ?? []) {
			if (
				!f.is_kev &&
				!f.is_new &&
				f.severity !== Severity.CRITICAL &&
				f.severity !== Severity.HIGH
			)
				continue;
			rows.push({
				group: 'Exposure',
				area: severityLabel(f.severity),
				tone:
					f.severity === Severity.CRITICAL
						? 'critical'
						: f.is_kev || f.severity === Severity.HIGH
							? 'high'
							: 'info',
				title: f.name || f.template_id,
				detail: f.host_count > 1 ? plural(f.host_count, 'affected host') : f.host || f.template_id,
				reason: f.is_kev
					? 'Listed in KEV'
					: f.is_new
						? 'First seen'
						: f.host_count > 1
							? 'Multiple hosts'
							: 'Open finding',
				observed: risk.observed_at,
				href: findings('template=' + quoted(f.template_id))
			});
		}
		if (vulns?.targets_dropped)
			rows.push({
				group: 'Coverage',
				area: 'Scan coverage',
				tone: 'warning',
				title: plural(vulns.targets_dropped, 'host') + ' with incomplete coverage',
				detail: 'View scan coverage',
				reason: 'Incomplete',
				observed: risk.observed_at,
				href: ROUTES.scan(id)
			});
	}
	if (cloud?.open_count && cloud.covered && cloud.target_id === target_id)
		rows.push({
			group: 'Exposure',
			area: 'Cloud',
			tone: 'high',
			title: plural(cloud.open_count, 'open storage bucket'),
			detail: 'Anonymous listing or read access',
			reason: 'Public access',
			observed: cloud.observed_at,
			href: ROUTES.target(target_id, CLOUD_STORAGE_TAB)
		});
	const infections = detail?.infostealer;
	if (infections?.total)
		rows.push({
			group: 'Exposure',
			area: 'Identity',
			tone: 'high',
			title: plural(infections.total, 'infostealer infection'),
			detail: plural(infections.host_count, 'affected host'),
			reason: 'Credentials',
			observed: infections.checked_at,
			href: ROUTES.target(target_id, 'infostealer')
		});
	if (services?.scan_id && sensitive_services)
		rows.push({
			group: 'Exposure',
			area: 'Services',
			tone: 'warning',
			title: plural(sensitive_services, 'sensitive port'),
			detail: 'Database, remote access or admin services',
			reason: 'Open ports',
			observed: services.observed_at,
			href: ROUTES.scanTab(services.scan_id, SERVICES.tab, {
				[SERVICES.queryParam]: 'is:sensitive'
			})
		});
	if (web?.scan_id) {
		for (const cert of certs ?? []) {
			if (!cert.count || (cert.key !== 'expired' && cert.key !== 'week')) continue;
			rows.push({
				group: 'Exposure',
				area: 'TLS',
				tone: 'warning',
				title: plural(cert.count, 'certificate'),
				detail: 'Web assets with certificate deadlines',
				reason: cert.key === 'expired' ? 'Expired' : 'Due in 7 days',
				observed: web.observed_at,
				href: ROUTES.scanTab(web.scan_id, WEB.tab, { [WEB.queryParam]: cert.query })
			});
		}
		if (web.added)
			rows.push({
				group: 'Changes',
				area: 'Web',
				tone: 'info',
				title: plural(web.added, 'new web asset'),
				detail: web.gone
					? plural(web.gone, 'previous asset') + ' not seen'
					: 'Since the previous web scan',
				reason: 'New assets',
				observed: web.observed_at,
				href: ROUTES.scanTab(web.scan_id, WEB.tab, { [WEB.queryParam]: 'is:new' })
			});
	}
	const apps = detail?.mobile_apps;
	if (apps?.new)
		rows.push({
			group: 'Changes',
			area: 'Mobile',
			tone: 'info',
			title: plural(apps.new, 'new mobile app'),
			detail:
				plural(apps.ios, 'iOS app') + ' · ' + plural(apps.android, 'Android app') + ' in inventory',
			reason: 'First seen',
			observed: apps.checked_at,
			href: ROUTES.target(target_id, MOBILE_APPS_TAB)
		});
	if (apps?.hosts_failed && apps.total)
		rows.push({
			group: 'Coverage',
			area: 'Mobile',
			tone: 'warning',
			title: plural(apps.hosts_failed, 'host') + ' not checked',
			detail: 'Mobile app associations',
			reason: 'Lookup failed',
			observed: apps.checked_at,
			href: ROUTES.target(target_id, MOBILE_APPS_TAB)
		});
	return rows;
}
