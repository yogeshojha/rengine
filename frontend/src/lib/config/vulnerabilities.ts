import Bug from '@lucide/svelte/icons/bug';
import Braces from '@lucide/svelte/icons/braces';
import Chrome from '@lucide/svelte/icons/chrome';
import CircleHelp from '@lucide/svelte/icons/circle-help';
import Cloud from '@lucide/svelte/icons/cloud';
import FileText from '@lucide/svelte/icons/file-text';
import FileWarning from '@lucide/svelte/icons/file-warning';
import Fingerprint from '@lucide/svelte/icons/fingerprint';
import Flame from '@lucide/svelte/icons/flame';
import Globe from '@lucide/svelte/icons/globe';
import IdCard from '@lucide/svelte/icons/id-card';
import KeyRound from '@lucide/svelte/icons/key-round';
import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
import Lock from '@lucide/svelte/icons/lock';
import Network from '@lucide/svelte/icons/network';
import Plug from '@lucide/svelte/icons/plug';
import ScanLine from '@lucide/svelte/icons/scan-line';
import ShieldAlert from '@lucide/svelte/icons/shield-alert';
import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal';
import Unlink from '@lucide/svelte/icons/unlink';
import type { IconComponent } from './icons';

export const CVE_ID = /^CVE-\d{4}-\d{4,7}$/i;

export enum Severity {
	CRITICAL = 'critical',
	HIGH = 'high',
	MEDIUM = 'medium',
	LOW = 'low',
	INFO = 'info',
	UNKNOWN = 'unknown'
}

export const SEVERITY_ORDER: string[] = [
	Severity.CRITICAL,
	Severity.HIGH,
	Severity.MEDIUM,
	Severity.LOW,
	Severity.INFO,
	Severity.UNKNOWN
];

export const SEVERITY_LABELS: Record<string, string> = {
	[Severity.CRITICAL]: 'Critical',
	[Severity.HIGH]: 'High',
	[Severity.MEDIUM]: 'Medium',
	[Severity.LOW]: 'Low',
	[Severity.INFO]: 'Info',
	[Severity.UNKNOWN]: 'Unknown'
};

export const SEVERITY_HELP: Record<string, string> = {
	[Severity.CRITICAL]: 'Potential for system compromise or major data loss.',
	[Severity.HIGH]: 'Potential for significant loss of confidentiality, integrity or availability.',
	[Severity.MEDIUM]: 'Exploitable under specific conditions.',
	[Severity.LOW]: 'Minor security weakness.',
	[Severity.INFO]: 'An observation, not a weakness.',
	[Severity.UNKNOWN]: 'Severity unspecified.'
};

export const SEVERITY_FILL: Record<string, string> = {
	[Severity.CRITICAL]: 'var(--sev-critical)',
	[Severity.HIGH]: 'var(--sev-high)',
	[Severity.MEDIUM]: 'var(--sev-medium)',
	[Severity.LOW]: 'var(--sev-low)',
	[Severity.INFO]: 'var(--sev-info)',
	[Severity.UNKNOWN]: 'var(--sev-info)'
};

export const SEVERITY_TEXT: Record<string, string> = {
	[Severity.CRITICAL]: 'text-sev-critical-ink',
	[Severity.HIGH]: 'text-sev-high-ink',
	[Severity.MEDIUM]: 'text-sev-medium-ink',
	[Severity.LOW]: 'text-sev-low-ink',
	[Severity.INFO]: 'text-sev-info-ink',
	[Severity.UNKNOWN]: 'text-sev-info-ink'
};

export const SEVERITY_CHIP: Record<string, { chip: string; edge: string; ink: string }> = {
	[Severity.CRITICAL]: {
		chip: 'bg-sev-critical-wash text-sev-critical-ink',
		edge: 'bg-sev-critical',
		ink: 'text-sev-critical-ink'
	},
	[Severity.HIGH]: {
		chip: 'bg-sev-high-wash text-sev-high-ink',
		edge: 'bg-sev-high',
		ink: 'text-sev-high-ink'
	},
	[Severity.MEDIUM]: {
		chip: 'bg-sev-medium-wash text-sev-medium-ink',
		edge: 'bg-sev-medium',
		ink: 'text-sev-medium-ink'
	},
	[Severity.LOW]: {
		chip: 'bg-sev-low-wash text-sev-low-ink',
		edge: 'bg-sev-low',
		ink: 'text-sev-low-ink'
	},
	[Severity.INFO]: {
		chip: 'bg-sev-info-wash text-sev-info-ink',
		edge: 'bg-sev-info',
		ink: 'text-sev-info-ink'
	},
	[Severity.UNKNOWN]: {
		chip: 'bg-sev-info-wash text-sev-info-ink',
		edge: 'bg-sev-info',
		ink: 'text-sev-info-ink'
	}
};

export const ACTIONABLE_SEVERITIES: string[] = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM];

export enum CorroborationBasis {
	CVE = 'cve',
	CWE = 'cwe'
}

export const CORROBORATION_BASIS_LABELS: Record<string, string> = {
	[CorroborationBasis.CVE]: 'Names the same CVE',
	[CorroborationBasis.CWE]: 'Names the same weakness class'
};

export function severityRank(value: string | null | undefined): number {
	const index = SEVERITY_ORDER.indexOf((value ?? '').toLowerCase());
	return index === -1 ? SEVERITY_ORDER.indexOf(Severity.UNKNOWN) : index;
}

export function severityLabel(value: string | null | undefined): string {
	return SEVERITY_LABELS[value ?? ''] ?? 'Unknown';
}

export enum VulnState {
	OPEN = 'open',
	CONFIRMED = 'confirmed',
	FALSE_POSITIVE = 'false_positive',
	ACCEPTED = 'accepted'
}

export const VULN_STATES: string[] = [
	VulnState.OPEN,
	VulnState.CONFIRMED,
	VulnState.FALSE_POSITIVE,
	VulnState.ACCEPTED
];

export const VULN_STATE_LABELS: Record<string, string> = {
	[VulnState.OPEN]: 'Open',
	[VulnState.CONFIRMED]: 'Confirmed',
	[VulnState.FALSE_POSITIVE]: 'False positive',
	[VulnState.ACCEPTED]: 'Risk accepted'
};

export const VULN_STATE_KEYS: Record<string, string> = {
	[VulnState.OPEN]: 'o',
	[VulnState.CONFIRMED]: 'c',
	[VulnState.FALSE_POSITIVE]: 'f',
	[VulnState.ACCEPTED]: 'a'
};

export const SUPPRESSED_STATES: string[] = [VulnState.FALSE_POSITIVE, VulnState.ACCEPTED];

// mirrors shared/definitions/vulnerabilities.py:Protocol
export enum Protocol {
	HTTP = 'http',
	NETWORK = 'network',
	DNS = 'dns',
	SSL = 'ssl',
	FILE = 'file',
	HEADLESS = 'headless',
	JAVASCRIPT = 'javascript',
	WEBSOCKET = 'websocket',
	WHOIS = 'whois',
	OTHER = 'other'
}

export const HTTP_PROTOCOL = Protocol.HTTP;

export const PROTOCOL_LABELS: Record<string, string> = {
	[Protocol.HTTP]: 'HTTP',
	[Protocol.NETWORK]: 'Network',
	[Protocol.DNS]: 'DNS',
	[Protocol.SSL]: 'TLS',
	[Protocol.FILE]: 'File',
	[Protocol.HEADLESS]: 'Browser',
	[Protocol.JAVASCRIPT]: 'JavaScript',
	[Protocol.WEBSOCKET]: 'WebSocket',
	[Protocol.WHOIS]: 'WHOIS',
	[Protocol.OTHER]: 'Other'
};

export const PROTOCOL_ICONS: Record<string, IconComponent> = {
	[Protocol.HTTP]: Globe,
	[Protocol.NETWORK]: Plug,
	[Protocol.DNS]: Network,
	[Protocol.SSL]: Lock,
	[Protocol.FILE]: FileText,
	[Protocol.HEADLESS]: Chrome,
	[Protocol.JAVASCRIPT]: Braces,
	[Protocol.WEBSOCKET]: ScanLine,
	[Protocol.WHOIS]: IdCard,
	[Protocol.OTHER]: CircleHelp
};

// mirrors shared/definitions/vulnerabilities.py:Scanner
export enum Scanner {
	NUCLEI = 'nuclei',
	DALFOX = 'dalfox',
	RENGINE = 'rengine',
	MANUAL = 'manual'
}

export const SCANNER_LABELS: Record<string, string> = {
	[Scanner.NUCLEI]: 'Nuclei',
	[Scanner.DALFOX]: 'Dalfox',
	[Scanner.RENGINE]: 'reNgine',
	[Scanner.MANUAL]: 'Manual testing'
};

export const TEMPLATE_SET_ICONS: Record<string, IconComponent> = {
	kev: Flame,
	cve: ShieldAlert,
	panel: LayoutDashboard,
	exposure: FileWarning,
	misconfiguration: SlidersHorizontal,
	'default-login': KeyRound,
	takeover: Unlink,
	injection: Bug,
	cloud: Cloud,
	network: Plug,
	ssl: Lock,
	dns: Network,
	headless: Chrome,
	technologies: Fingerprint
};

export const TEMPLATE_SET_LABELS: Record<string, string> = {
	kev: 'Known exploited',
	cve: 'Published CVEs',
	panel: 'Exposed panels',
	exposure: 'Exposed data',
	misconfiguration: 'Misconfiguration',
	'default-login': 'Default credentials',
	takeover: 'Subdomain takeover',
	injection: 'Injection',
	cloud: 'Cloud storage',
	network: 'Network services',
	ssl: 'TLS and certificates',
	dns: 'DNS hygiene',
	headless: 'Browser templates',
	technologies: 'Technology versions'
};

export const TemplateOrigin = { OFFICIAL: 'official', CUSTOM: 'custom' } as const;

export const TEMPLATE_ORIGIN_LABELS: Record<string, string> = {
	[TemplateOrigin.OFFICIAL]: 'Official templates',
	[TemplateOrigin.CUSTOM]: 'Custom templates'
};

export enum CoverageStatus {
	COMPLETED = 'completed',
	PARTIAL = 'partial',
	FAILED = 'failed',
	SKIPPED = 'skipped'
}

export const COVERAGE_STATUS_LABELS: Record<string, string> = {
	[CoverageStatus.COMPLETED]: 'Completed',
	[CoverageStatus.PARTIAL]: 'Partial',
	[CoverageStatus.FAILED]: 'Failed',
	[CoverageStatus.SKIPPED]: 'Not run'
};

export const MAX_TEMPLATE_UPLOAD = 50;
export const EPSS_HIGH = 0.5;

export const VULN_STAGE = 'vulnerability_scan';
