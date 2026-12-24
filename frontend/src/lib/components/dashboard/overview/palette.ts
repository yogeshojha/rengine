import { shortcuts, type Shortcut } from './shortcuts';
import Sunrise from '@lucide/svelte/icons/sunrise';
import ListChecks from '@lucide/svelte/icons/list-checks';
import CircleCheck from '@lucide/svelte/icons/circle-check';
import CircleAlert from '@lucide/svelte/icons/circle-alert';
import Activity from '@lucide/svelte/icons/activity';
import CalendarDays from '@lucide/svelte/icons/calendar-days';
import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal';
import FilterX from '@lucide/svelte/icons/filter-x';
import BookmarkPlus from '@lucide/svelte/icons/bookmark-plus';
import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
import RefreshCw from '@lucide/svelte/icons/refresh-cw';
import Download from '@lucide/svelte/icons/download';
import type { PaletteCommand } from '$lib/config/command-palette';
import { DASHBOARD_WINDOWS, type DashboardOverview } from '$lib/types/dashboard';
import { freshness } from '$lib/utilities/dashboard-summary';
import { formatDay } from '$lib/utilities/dates';
import { plural } from '$lib/utilities/strings';
import { isScoped } from '$lib/utilities/surface-scope';
import { dashboardStore as store } from '$lib/stores/dashboard.svelte';
import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
import type { useBriefing } from './briefing.svelte';
import type { useQueue } from './queue.svelte';

interface DashboardContext {
	overview: DashboardOverview;
	briefing: ReturnType<typeof useBriefing>;
	queue: ReturnType<typeof useQueue>;
	visible: (id: string) => boolean;
	maximize: (key: 'board' | 'briefing' | 'monitoring' | Shortcut) => void;
	review: (filter: 'gaps' | 'all') => void;
	clear: () => void;
	save: () => void;
	customize: () => void;
	reset: () => void;
	download: () => void;
}

export function dashboardCommands(ctx: DashboardContext): PaletteCommand[] {
	const { overview, briefing, queue, visible, maximize } = ctx;
	const commands: PaletteCommand[] = [];
	function add(
		id: string,
		label: string,
		icon: PaletteCommand['icon'],
		run: () => void,
		keywords: string,
		suggest?: number,
		hint?: string
	) {
		commands.push({
			id: 'dashboard:' + id,
			label,
			icon,
			run,
			keywords,
			group: 'page',
			suggest,
			hint
		});
	}
	if (!store.loading)
		add(
			'refresh',
			'Refresh dashboard',
			RefreshCw,
			() => store.refresh(),
			'reload update',
			store.error ? 100 : undefined,
			store.error ? 'Retry' : undefined
		);
	if (isScoped(store.scope))
		add(
			'clear',
			'Clear dashboard filters',
			FilterX,
			ctx.clear,
			'reset scope',
			overview.targets_total ? undefined : 95
		);
	add('save', 'Save current view', BookmarkPlus, ctx.save, 'bookmark filters layout');
	add('customize', 'Customize dashboard', SlidersHorizontal, ctx.customize, 'widgets layout', 0);
	if (dashboardLayout.customized)
		add('reset', 'Reset dashboard layout', RotateCcw, ctx.reset, 'default widgets');
	for (const w of DASHBOARD_WINDOWS) {
		if (w.key !== store.window)
			add(
				'period:' + w.key,
				'Last ' + w.words,
				CalendarDays,
				() => store.setWindow(w.key),
				'dashboard period ' + w.key
			);
	}
	for (const { key, label, icon, keywords } of shortcuts) {
		if (!overview.targets_total && key !== 'programs') continue;
		if (visible(key)) add(key, label, icon, () => maximize(key), keywords, 0);
	}
	if (!overview.targets_total) return commands;
	if (store.surfaceRisk)
		add(
			'export',
			'Export target summary',
			Download,
			ctx.download,
			'dashboard download csv',
			undefined,
			'CSV'
		);
	add(
		'targets',
		'Review targets',
		ListChecks,
		() => ctx.review('all'),
		'inventory',
		0,
		plural(overview.targets_total, 'target')
	);
	if (visible('briefing') && briefing.days.length) {
		const { index: day, unread } = briefing.next;
		const date = briefing.days[day].date;
		const when = date === new Date().toISOString().slice(0, 10) ? 'Today' : formatDay(date);
		add(
			'briefing',
			'Daily briefing',
			Sunrise,
			() => {
				briefing.select(day);
				briefing.collapse(false);
				maximize('briefing');
			},
			'morning unread daily news',
			unread ? 90 : 0,
			unread ? when + ' · ' + unread + ' unread' : when
		);
	}
	if (visible('board')) {
		const available = queue.ready && !queue.failed;
		const openQueue = (tab: 'pending' | 'reviewed') => {
			queue.tab = tab;
			maximize('board');
		};
		const partial = queue.remaining ? ' · partial' : '';
		add(
			'queue',
			available && (queue.pending || queue.remaining) && queue.pending < queue.total
				? 'Continue review'
				: 'Review queue',
			ListChecks,
			() => openQueue('pending'),
			'start continue review queue pending findings',
			available && (queue.pending || queue.remaining) ? 70 : 0,
			available
				? !queue.pending && queue.remaining
					? plural(queue.remaining, 'group') + ' left to check'
					: queue.pending + ' pending' + partial
				: undefined
		);
		if (available && queue.total > queue.pending)
			add(
				'reviewed',
				'Reviewed groups',
				CircleCheck,
				() => openQueue('reviewed'),
				'recently reviewed groups',
				0,
				queue.total - queue.pending + ' reviewed' + partial
			);
	}
	if (visible('monitoring')) {
		const at = Date.parse(overview.generated_at);
		const gaps = overview.targets.filter((t) => freshness(t, at) !== 'completed').length;
		if (gaps)
			add(
				'gaps',
				'Review coverage gaps',
				CircleAlert,
				() => ctx.review('gaps'),
				'monitoring stale incomplete missed',
				55,
				plural(gaps, 'target')
			);
		add(
			'monitoring',
			'Monitoring health',
			Activity,
			() => maximize('monitoring'),
			'coverage schedule',
			0
		);
	}
	return commands;
}
