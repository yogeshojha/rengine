import LayoutDashboardIcon from '@lucide/svelte/icons/layout-dashboard';
import SparklesIcon from '@lucide/svelte/icons/sparkles';
import TargetIcon from '@lucide/svelte/icons/target';
import RadarIcon from '@lucide/svelte/icons/radar';
import StickyNoteIcon from '@lucide/svelte/icons/sticky-note';
import ZapIcon from '@lucide/svelte/icons/zap';
import NewspaperIcon from '@lucide/svelte/icons/newspaper';
import LayersIcon from '@lucide/svelte/icons/layers';
import WorkflowIcon from '@lucide/svelte/icons/workflow';
import NinjaIcon from '$lib/components/icons/ninja.svelte';
import LibraryIcon from '@lucide/svelte/icons/library';
import FileTextIcon from '@lucide/svelte/icons/file-text';
import ScanEyeIcon from '@lucide/svelte/icons/scan-eye';
import PlugIcon from '@lucide/svelte/icons/plug';
import Settings2Icon from '@lucide/svelte/icons/settings-2';
import type { NavChild, NavGroup, NavItem } from './nav-main.svelte';
import { ASSET_DIMENSIONS, FINDINGS_ROOT, SURFACE } from '$lib/config/surface';
import { FINDINGS_PATHS, ROUTES, routeLabels } from '$lib/config/routes';
import { Capability } from '$lib/config/capabilities';
import { Feature } from '$lib/config/features';
import { may } from '$lib/utilities/features';
import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
import { liveScans } from '$lib/stores/live-scans.svelte';
import { projectsStore } from '$lib/stores/projects.svelte';
import { reports } from '$lib/stores/reports.svelte';
import { whatsNewStore } from '$lib/stores/whats-new.svelte';
import { bountyVocabulary } from '$lib/stores/bounty-vocabulary.svelte';
import { sidebarLayout } from '$lib/stores/sidebar-layout.svelte';
import { compactCount, COMPACT_FROM_SHORT } from '$lib/utilities/numbers';

export const LOCKED_NAV_ITEMS: readonly string[] = ['dashboard', 'settings'];

const held = (item: NavChild) => !item.feature || may(item.feature);

function granted(groups: NavGroup[]): NavGroup[] {
	return groups.map((group) => ({
		...group,
		items: group.items
			.filter(held)
			.map((item) => (item.items ? { ...item, items: item.items.filter(held) } : item))
	}));
}

function visible(groups: NavGroup[]): NavGroup[] {
	const out: NavGroup[] = [];
	for (const group of groups) {
		const items: NavItem[] = [];
		for (const item of group.items) {
			if (sidebarLayout.hidden(item.id)) continue;
			if (!item.items) {
				items.push(item);
				continue;
			}
			const children = item.items.filter((c) => !sidebarLayout.hidden(c.id));
			if (children.length) items.push({ ...item, items: children });
		}
		if (items.length) out.push({ ...group, items });
	}
	return out;
}

export interface NavTrail {
	/** section and item crumbs, as the sidebar names them */
	crumbs: { label: string; href: string }[];
	/** path segments the crumbs stand for */
	depth: number;
	/** lit through `match`: the last of those segments still needs its own crumb */
	sibling: boolean;
}

const pathOf = (url: string) => url.split('?')[0];
const depthOf = (path: string) => path.split('/').filter(Boolean).length;

/** Breadcrumb trail for `path` from the nav item the sidebar lights for it, null when none does. */
export function navTrail(groups: NavGroup[], path: string): NavTrail | null {
	const entries = groups.flatMap((group) =>
		group.items.flatMap((item): [NavChild, NavItem | null][] =>
			item.items?.length ? item.items.map((child) => [child, item]) : [[item, null]]
		)
	);
	let best: NavTrail | null = null;
	let bestLength = -1;
	for (const [item, parent] of entries) {
		const own = pathOf(item.url);
		const bases: [string, boolean][] = [
			[own, item.exact ?? false],
			...(item.match ?? []).map((m): [string, boolean] => [pathOf(m), false])
		];
		for (const [base, exact] of bases) {
			const hit = path === base || (!exact && path.startsWith(base + '/'));
			if (!hit || base.length <= bestLength) continue;
			const crumbs: NavTrail['crumbs'] = [];
			if (parent) crumbs.push({ label: parent.title, href: parent.url });
			// an exact child on its section's own url is the section's landing page
			if (!(parent && item.exact && own === pathOf(parent.url)))
				crumbs.push({ label: item.title, href: item.url });
			best = { crumbs, depth: depthOf(base), sibling: base !== own };
			bestLength = base.length;
		}
	}
	return best;
}

export function useSidebarNav() {
	const bountyOn = $derived(capabilitiesStore.has(Capability.BOUNTY_PROGRAMS));
	const reportPlatforms = $derived(
		may(Feature.BOUNTY_HUB) ? bountyVocabulary.platforms.filter((p) => p.tracks_reports) : []
	);
	const findings = SURFACE[FINDINGS_ROOT];
	const liveReports = $derived(
		reports.rowsProjectId === projectsStore.activeProject?.id ? reports.liveCount : 0
	);

	const main = $derived<NavGroup[]>([
		{
			label: null,
			items: [
				{
					id: 'dashboard',
					title: routeLabels.dashboard,
					url: ROUTES.dashboard,
					icon: LayoutDashboardIcon
				},
				{
					id: 'ask',
					title: routeLabels.ask,
					url: ROUTES.ask(),
					icon: SparklesIcon,
					feature: Feature.AI
				},
				{
					id: 'whats-new',
					title: routeLabels['whats-new'],
					url: ROUTES.whatsNew(),
					icon: NewspaperIcon,
					badge: whatsNewStore.unseen
						? { label: compactCount(whatsNewStore.unseen, COMPACT_FROM_SHORT) }
						: null
				},
				{ id: 'targets', title: routeLabels.targets, url: ROUTES.targets, icon: TargetIcon },
				{ id: 'notes', title: routeLabels.notes, url: ROUTES.notes, icon: StickyNoteIcon }
			]
		},
		{
			label: routeLabels.surface,
			items: [
				{
					id: 'assets',
					title: routeLabels.assets,
					url: ROUTES.surface(ASSET_DIMENSIONS[0].tab),
					icon: LayersIcon,
					items: ASSET_DIMENSIONS.map((spec) => ({
						id: `assets:${spec.tab}`,
						title: spec.label,
						url: ROUTES.surface(spec.tab)
					}))
				},
				{
					id: 'findings',
					title: findings.label,
					url: ROUTES.surface(findings.tab),
					icon: findings.icon,
					match: FINDINGS_PATHS
				},
				{
					id: 'exposures',
					title: routeLabels.exposures,
					url: ROUTES.exposures(),
					icon: ScanEyeIcon
				}
			]
		},
		{
			label: routeLabels.operations,
			items: [
				{
					id: 'scans',
					title: routeLabels.scans,
					url: ROUTES.scans,
					icon: RadarIcon,
					badge: liveScans.running ? { label: String(liveScans.running), live: true } : null
				},
				{
					id: 'scan-setup',
					title: routeLabels.engineSetup,
					url: ROUTES.engines,
					icon: WorkflowIcon,
					items: [
						{ id: 'engines', title: routeLabels.engines, url: ROUTES.engines },
						{ id: 'contexts', title: routeLabels.contexts, url: ROUTES.contexts },
						{ id: 'schedules', title: routeLabels.schedules, url: ROUTES.schedules }
					]
				},
				{ id: 'tripwires', title: routeLabels.tripwires, url: ROUTES.tripwires(), icon: ZapIcon },
				{
					id: 'reports',
					title: routeLabels.reports,
					url: ROUTES.reports(),
					icon: FileTextIcon,
					feature: Feature.REPORTING,
					badge: liveReports ? { label: String(liveReports), live: true } : null
				},
				...(bountyOn
					? [
							{
								id: 'bounty-hub',
								title: routeLabels['bounty-hub'],
								url: ROUTES.bountyHub(),
								icon: NinjaIcon,
								feature: Feature.BOUNTY_HUB,
								items: reportPlatforms.length
									? [
											{
												id: 'bounty-hub:programs',
												title: routeLabels.programs,
												url: ROUTES.bountyHub(),
												exact: true
											},
											...reportPlatforms.map((p) => ({
												id: `bounty-hub:${p.key}`,
												title: p.label,
												url: ROUTES.bountyReports(p.key)
											}))
										]
									: undefined
							}
						]
					: [])
			]
		}
	]);

	const footer = $derived<NavGroup[]>([
		{
			label: null,
			items: [
				{ id: 'arsenal', title: routeLabels.arsenal, url: ROUTES.arsenal(), icon: LibraryIcon },
				{
					id: 'integrations',
					title: routeLabels.integrations,
					url: ROUTES.connectors(),
					icon: PlugIcon,
					items: [
						{ id: 'connectors', title: routeLabels.connectors, url: ROUTES.connectors() },
						{
							id: 'issue-trackers',
							title: routeLabels['issue-trackers'],
							url: ROUTES.issueTrackers()
						},
						{
							id: 'remote-control',
							title: routeLabels['remote-control'],
							url: ROUTES.remoteControl()
						},
						{ id: 'agents', title: routeLabels.agents, url: ROUTES.agents() }
					]
				},
				{
					id: 'settings',
					title: routeLabels.settings,
					url: ROUTES.settings(),
					icon: Settings2Icon
				}
			]
		}
	]);

	const grantedMain = $derived(granted(main));
	const grantedFooter = $derived(granted(footer));
	const shownMain = $derived(visible(grantedMain));
	const shownFooter = $derived(visible(grantedFooter));

	return {
		get bountyOn() {
			return bountyOn;
		},
		get all(): NavGroup[] {
			return [...grantedMain, ...grantedFooter];
		},
		get main() {
			return shownMain;
		},
		get footer() {
			return shownFooter;
		}
	};
}
