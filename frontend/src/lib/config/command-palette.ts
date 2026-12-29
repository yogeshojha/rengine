import Ban from '@lucide/svelte/icons/ban';
import Cog from '@lucide/svelte/icons/cog';
import FolderOpen from '@lucide/svelte/icons/folder-open';
import Newspaper from '@lucide/svelte/icons/newspaper';
import GitCompareArrows from '@lucide/svelte/icons/git-compare-arrows';
import Link2 from '@lucide/svelte/icons/link-2';
import Monitor from '@lucide/svelte/icons/monitor';
import Moon from '@lucide/svelte/icons/moon';
import Pause from '@lucide/svelte/icons/pause';
import Play from '@lucide/svelte/icons/play';
import Sun from '@lucide/svelte/icons/sun';

import Award from '@lucide/svelte/icons/award';
import CalendarClock from '@lucide/svelte/icons/calendar-clock';
import FileText from '@lucide/svelte/icons/file-text';
import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
import Plug from '@lucide/svelte/icons/plug';
import Bot from '@lucide/svelte/icons/bot';
import ScanEye from '@lucide/svelte/icons/scan-eye';
import Settings2 from '@lucide/svelte/icons/settings-2';
import ShieldAlert from '@lucide/svelte/icons/shield-alert';
import StickyNote from '@lucide/svelte/icons/sticky-note';
import Library from '@lucide/svelte/icons/library';
import MessageSquare from '@lucide/svelte/icons/message-square';
import SquareKanban from '@lucide/svelte/icons/square-kanban';
import Radar from '@lucide/svelte/icons/radar';
import Target from '@lucide/svelte/icons/target';
import Workflow from '@lucide/svelte/icons/workflow';
import UserRound from '@lucide/svelte/icons/user-round';
import Zap from '@lucide/svelte/icons/zap';

import type { IconComponent } from './icons';
import { CALLBACK_SERVER } from './oast';
import { Capability, type CapabilityKey } from './capabilities';
import { Feature } from './features';
import { ADMIN_SETTINGS, ROUTES, routeLabels, SETTINGS_SECTIONS } from './routes';
import { SURFACE_ORDER } from './surface';
import type { PaletteScope } from '$lib/utilities/palette';
import { plural } from '$lib/utilities/strings';
import { isOpenStatus } from '$lib/utilities/scan-status';
import type { ScanRead } from '$lib/types/scan';
import type { Project } from '$lib/types/project';

export const PALETTE_GROUPS = [
	'page',
	'views',
	'projects',
	'run',
	'create',
	'pages',
	'instance'
] as const;
export type PaletteGroup = (typeof PALETTE_GROUPS)[number];

export const GROUP_LABELS: Record<PaletteGroup, string> = {
	views: 'Saved views',
	projects: 'Projects',
	run: 'Run',
	create: 'Create',
	pages: 'Pages',
	page: 'This page',
	instance: 'Instance'
};

export interface PaletteCommand {
	id: string;
	label: string;
	hint?: string;
	keywords?: string;
	icon: IconComponent;
	group: PaletteGroup;
	/** Context weight for non-mutating suggestions. Zero means learn from usage only. */
	suggest?: number;
	current?: boolean;
	run: () => void;
}

export interface PaletteActions {
	go: (href: string) => void;
	addTarget: () => void;
	startScan: (value?: string) => void;
	pause: (scan: ScanRead) => void;
	resume: (scan: ScanRead) => void;
	cancel: (scan: ScanRead) => void;
	cancelAll: () => void;
	copyLink: () => void;
	switchProject: (project: Project) => void;
	setTheme: (mode: 'light' | 'dark' | 'system') => void;
}

export interface PaletteContext {
	scope: PaletteScope;
	liveScans: ScanRead[];
	projects: Project[];
	activeProjectId: string;
	pathname: string;
	recentProjects: string[];
	has: (capability: CapabilityKey) => boolean;
	may: (feature: Feature) => boolean;
	isAdmin: boolean;
	actions: PaletteActions;
}

const MAX_RUN_COMMANDS = 6;

const runLabel = (scan: ScanRead) => scan.execution_config.target_value ?? scan.engine_name;

function runCommands(ctx: PaletteContext): PaletteCommand[] {
	const { scope, actions } = ctx;
	const scans = ctx.may(Feature.SCANS);
	const out: PaletteCommand[] = [];

	if (scans) {
		out.push({
			id: 'scan:start',
			label: 'Start scan',
			icon: Play,
			group: 'run',
			keywords: 'launch run new scan',
			run: () => actions.startScan()
		});
	}

	if (scans && scope.targetValue) {
		out.push({
			id: 'scan:start-scoped',
			label: 'Start scan on this target',
			hint: scope.targetValue,
			icon: Play,
			group: 'run',
			keywords: `launch ${scope.targetValue}`,
			run: () => actions.startScan(scope.targetValue ?? undefined)
		});
	}

	if (scope.targetId) {
		const targetId = scope.targetId;
		out.push({
			id: 'target:history',
			label: 'View run history',
			hint: scope.label,
			icon: Radar,
			group: 'page',
			keywords: 'past runs reports',
			suggest: 85,
			run: () => actions.go(ROUTES.scansForTarget(targetId))
		});
	}

	if (scope.scanId) {
		out.push({
			id: 'scan:compare',
			label: 'Compare runs',
			hint: scope.label,
			icon: GitCompareArrows,
			group: 'run',
			keywords: 'diff changes delta',
			suggest: 90,
			run: () => actions.go(ROUTES.compare(scope.scanId as string))
		});
	}

	if (!scans) return out;

	for (const scan of ctx.liveScans
		.filter((s) => isOpenStatus(s.status))
		.slice(0, MAX_RUN_COMMANDS)) {
		const label = runLabel(scan);
		if (scan.status === 'paused') {
			out.push({
				id: `scan:resume:${scan.id}`,
				label: 'Resume scan',
				hint: label,
				icon: Play,
				group: 'run',
				keywords: label,
				run: () => actions.resume(scan)
			});
		} else if (scan.status === 'running') {
			out.push({
				id: `scan:pause:${scan.id}`,
				label: 'Pause scan',
				hint: label,
				icon: Pause,
				group: 'run',
				keywords: label,
				run: () => actions.pause(scan)
			});
		}
		out.push({
			id: `scan:cancel:${scan.id}`,
			label: 'Cancel scan',
			hint: label,
			icon: Ban,
			group: 'run',
			keywords: `stop ${label}`,
			run: () => actions.cancel(scan)
		});
	}

	if (ctx.liveScans.length > 1) {
		out.push({
			id: 'scan:cancel-all',
			label: 'Cancel all unfinished scans',
			hint: `${ctx.liveScans.length} unfinished`,
			icon: Ban,
			group: 'run',
			keywords: 'stop all',
			run: () => actions.cancelAll()
		});
	}

	return out;
}

function createCommands(ctx: PaletteContext): PaletteCommand[] {
	const out: [Feature, PaletteCommand][] = [
		[
			Feature.TARGETS,
			{
				id: 'create:target',
				label: 'Add target',
				icon: Target,
				group: 'create',
				keywords: 'new domain ip asn',
				run: () => ctx.actions.addTarget()
			}
		],
		[
			Feature.SCAN_SETUP,
			{
				id: 'create:engine',
				label: 'New engine',
				icon: Cog,
				group: 'create',
				keywords: 'configuration stages',
				run: () => ctx.actions.go(ROUTES.newEngine())
			}
		],
		[
			Feature.SCAN_SETUP,
			{
				id: 'create:context',
				label: 'New context',
				icon: Workflow,
				group: 'create',
				keywords: 'auth scope rate proxy',
				run: () => ctx.actions.go(ROUTES.newContext())
			}
		]
	];
	return out.filter(([feature]) => ctx.may(feature)).map(([, command]) => command);
}

interface Destination {
	id: string;
	label: string;
	href: string;
	icon: IconComponent;
	keywords?: string;
	capability?: CapabilityKey;
	feature?: Feature;
}

function destinations(isAdmin: boolean): Destination[] {
	const surfaces: Destination[] = SURFACE_ORDER.map((spec) => ({
		id: `page:${spec.tab}`,
		label: spec.label,
		href: ROUTES.surface(spec.tab),
		icon: spec.icon,
		keywords: spec.nounPlural
	}));

	const settings: Destination[] = SETTINGS_SECTIONS.filter(
		(section) => isAdmin || !ADMIN_SETTINGS.includes(section)
	).map((section) => ({
		id: `page:settings:${section}`,
		label: `${routeLabels.settings} · ${routeLabels[section] ?? section}`,
		href: ROUTES.settings(section),
		icon: Settings2,
		keywords: section.replace(/-/g, ' ')
	}));

	return [
		{
			id: 'page:dashboard',
			label: routeLabels.dashboard,
			href: ROUTES.dashboard,
			icon: LayoutDashboard,
			keywords: 'home overview'
		},
		{
			id: 'page:targets',
			label: routeLabels.targets,
			href: ROUTES.targets,
			icon: Target,
			keywords: 'scope assets owned'
		},
		...surfaces,
		{
			id: 'page:cves',
			label: routeLabels.cves,
			href: ROUTES.cves,
			icon: ShieldAlert,
			keywords: 'kev epss exploited'
		},
		{
			id: 'page:exposures',
			label: routeLabels.exposures,
			href: ROUTES.exposures(),
			icon: ScanEye,
			keywords: 'interest rules flagged'
		},
		{
			id: 'page:scans',
			label: routeLabels.scans,
			href: ROUTES.scans,
			icon: Radar,
			keywords: 'runs history'
		},
		{
			id: 'page:schedules',
			label: routeLabels.schedules,
			href: ROUTES.schedules,
			icon: CalendarClock,
			keywords: 'recurring cron interval'
		},
		{
			id: 'page:engines',
			label: routeLabels.engines,
			href: ROUTES.engines,
			icon: Cog,
			keywords: 'configuration stages'
		},
		{
			id: 'page:contexts',
			label: routeLabels.contexts,
			href: ROUTES.contexts,
			icon: Workflow,
			keywords: 'auth scope rate proxy'
		},
		{
			id: 'page:notes',
			label: routeLabels.notes,
			href: ROUTES.notes,
			icon: StickyNote
		},
		{
			id: 'page:tripwires',
			label: routeLabels.tripwires,
			href: ROUTES.tripwires(),
			icon: Zap,
			keywords: 'alert automation notify query fires'
		},
		{
			id: 'page:reports',
			label: routeLabels.reports,
			href: ROUTES.reports(),
			icon: FileText,
			keywords: 'pdf export deliverable',
			feature: Feature.REPORTING
		},
		{
			id: 'page:arsenal',
			label: routeLabels.arsenal,
			href: ROUTES.arsenal(),
			icon: Library,
			keywords: 'templates wordlists feeds library'
		},
		{
			id: 'page:connectors',
			label: routeLabels.connectors,
			href: ROUTES.connectors(),
			icon: Plug,
			keywords: 'burp proxy browsing'
		},
		{
			id: 'page:issue-trackers',
			label: routeLabels['issue-trackers'],
			href: ROUTES.issueTrackers(),
			icon: SquareKanban,
			keywords: 'jira github gitlab tickets issues tracker'
		},
		{
			id: 'page:remote-control',
			label: routeLabels['remote-control'],
			href: ROUTES.remoteControl(),
			icon: MessageSquare,
			keywords: 'telegram chat bot pairing'
		},
		{
			id: 'page:agents',
			label: routeLabels.agents,
			href: ROUTES.agents(),
			icon: Bot,
			keywords: 'mcp model context protocol agent keys tokens'
		},
		{
			id: 'page:whats-new',
			label: routeLabels['whats-new'],
			href: ROUTES.whatsNew(),
			icon: Newspaper,
			keywords: 'new changes since caught up what changed updates'
		},
		{
			id: 'page:bounty-hub',
			label: routeLabels['bounty-hub'],
			href: ROUTES.bountyHub(),
			icon: Award,
			keywords: 'programs watching platforms',
			capability: Capability.BOUNTY_PROGRAMS,
			feature: Feature.BOUNTY_HUB
		},
		{
			id: 'page:bounty-hub-settings',
			label: `${routeLabels['bounty-hub']} · ${routeLabels.settings}`,
			href: ROUTES.bountyHubSettings(),
			icon: Award,
			keywords: 'program sync feed interval alerts',
			capability: Capability.BOUNTY_PROGRAMS,
			feature: Feature.BOUNTY_HUB
		},
		{
			id: 'page:callback-server',
			label: `${routeLabels.arsenal} · ${CALLBACK_SERVER}`,
			href: ROUTES.callbackServer(),
			icon: Settings2,
			keywords: 'out-of-band oast interactsh callback'
		},
		{
			id: 'page:profile',
			label: 'My profile',
			href: ROUTES.profile,
			icon: UserRound,
			keywords: 'account preferences'
		},
		...settings
	];
}

function pageCommands(ctx: PaletteContext): PaletteCommand[] {
	const weights: Record<string, number> = {
		'page:dashboard': 18,
		'page:whats-new': 10,
		'page:notes': ctx.scope.kind === 'project' ? 0 : 25,
		'page:targets': ctx.pathname === ROUTES.dashboard ? 0 : 5
	};
	return destinations(ctx.isAdmin)
		.filter((d) => !d.capability || ctx.has(d.capability))
		.filter((d) => !d.feature || ctx.may(d.feature))
		.map((d) => ({
			id: d.id,
			current: ctx.pathname === d.href.split('?')[0],
			suggest: weights[d.id],
			label: d.label,
			icon: d.icon,
			group: 'pages' as const,
			keywords: d.keywords,
			run: () => ctx.actions.go(d.href)
		}));
}

function instanceCommands(ctx: PaletteContext): PaletteCommand[] {
	const projects: PaletteCommand[] = ctx.projects
		.filter((p) => p.id !== ctx.activeProjectId)
		.sort(
			(a, b) =>
				Number(ctx.recentProjects.includes(b.id)) - Number(ctx.recentProjects.includes(a.id)) ||
				a.name.localeCompare(b.name)
		)
		.map((project) => ({
			id: `project:${project.id}`,
			label: `Switch to ${project.name}`,
			hint:
				(ctx.recentProjects.includes(project.id) ? 'Recent · ' : '') +
				plural(project.target_count, 'target'),
			icon: FolderOpen,
			group: 'projects' as const,
			suggest: ctx.recentProjects.includes(project.id) ? 8 : 0,
			keywords: `project ${project.slug}`,
			run: () => ctx.actions.switchProject(project)
		}));

	return [
		...projects,
		{
			id: 'theme:light',
			label: 'Light theme',
			icon: Sun,
			group: 'instance',
			keywords: 'appearance mode',
			run: () => ctx.actions.setTheme('light')
		},
		{
			id: 'theme:dark',
			label: 'Dark theme',
			icon: Moon,
			group: 'instance',
			keywords: 'appearance mode',
			run: () => ctx.actions.setTheme('dark')
		},
		{
			id: 'theme:system',
			label: 'System theme',
			icon: Monitor,
			group: 'instance',
			keywords: 'appearance mode',
			run: () => ctx.actions.setTheme('system')
		}
	];
}

export function buildCommands(ctx: PaletteContext): PaletteCommand[] {
	return [
		...runCommands(ctx),
		...createCommands(ctx),
		{
			id: 'page:copy-link',
			label: 'Copy link to this page',
			icon: Link2,
			group: 'page' as const,
			keywords: 'share url address',
			suggest: ctx.scope.kind !== 'project' ? 35 : 0,
			run: () => ctx.actions.copyLink()
		},
		...pageCommands(ctx),
		...instanceCommands(ctx)
	];
}
