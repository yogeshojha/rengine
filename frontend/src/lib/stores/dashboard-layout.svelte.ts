import { browser } from '$app/environment';
import { STORAGE_KEYS } from '$lib/config/storage-keys';
import {
	DASHBOARD_WIDGETS,
	OVERVIEW_WIDGETS,
	widgetAvailable,
	widgetDefaultOn,
	widgetSpec,
	type DashboardWidgetSpec
} from '$lib/config/dashboard-widgets';
import { coerceInstanceMode, InstanceMode } from '$lib/config/capabilities';
import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
import { auth } from '$lib/stores/auth.svelte';
import { projectsStore } from '$lib/stores/projects.svelte';
import { SvelteMap } from 'svelte/reactivity';

export interface Stored {
	hidden: string[];
	shown: string[];
}

function key(mode: InstanceMode) {
	const user = auth.user?.id;
	const project = projectsStore.activeProject?.id;
	if (!user || !project) return null;
	return [STORAGE_KEYS.dashboardWidgets, mode, user, project].join(':');
}

const onDashboard = (id: string) => OVERVIEW_WIDGETS.some((key) => key === id);

function read(id: string | null, mode: InstanceMode): Stored {
	if (!browser || !id) return { hidden: [], shown: [] };
	try {
		let raw = localStorage.getItem(id);
		// Give an existing browser layout to the first project opened after the upgrade.
		if (raw === null) {
			const legacy = [STORAGE_KEYS.dashboardWidgets, mode].join(':');
			raw = localStorage.getItem(legacy);
			if (raw) {
				localStorage.setItem(id, raw);
				localStorage.removeItem(legacy);
			}
		}
		if (!raw) return { hidden: [], shown: [] };
		const parsed = JSON.parse(raw) as Partial<Stored>;
		return {
			hidden: Array.isArray(parsed.hidden) ? parsed.hidden.filter(onDashboard) : [],
			shown: Array.isArray(parsed.shown) ? parsed.shown.filter(onDashboard) : []
		};
	} catch {
		return { hidden: [], shown: [] };
	}
}

function write(id: string | null, value: Stored) {
	if (!browser || !id) return;
	try {
		localStorage.setItem(id, JSON.stringify(value));
	} catch {
		// storage unavailable
	}
}

function createDashboardLayout() {
	// Create the subscription before the first widget reads its preferences.
	// A reactive set created during that first read leaves its caller unsubscribed.
	const initial: Record<string, Stored> = {};
	const edits = new SvelteMap<string, Stored>();

	function layout(mode: InstanceMode) {
		const id = key(mode);
		const slot = id ?? mode;
		return edits.get(slot) ?? (initial[slot] ??= read(id, mode));
	}

	function persist(mode: InstanceMode, value: Stored) {
		const id = key(mode);
		edits.set(id ?? mode, value);
		write(id, value);
	}

	const mode = () => coerceInstanceMode(capabilitiesStore.mode);

	return {
		available(spec: DashboardWidgetSpec): boolean {
			return (
				onDashboard(spec.id) &&
				(spec.id !== 'programs' || mode() === InstanceMode.BugBounty) &&
				widgetAvailable(spec, capabilitiesStore.capabilities, auth.user?.effective_features ?? [])
			);
		},
		visible(id: string): boolean {
			const spec = widgetSpec(id);
			if (!spec) return false;
			const m = mode();
			if (!this.available(spec)) return false;
			const prefs = layout(m);
			if (prefs.hidden.includes(id)) return false;
			if (prefs.shown.includes(id)) return true;
			return widgetDefaultOn(spec, m);
		},
		hide(id: string) {
			if (!onDashboard(id)) return;
			const m = mode();
			const prefs = layout(m);
			if (prefs.hidden.includes(id)) return;
			persist(m, { hidden: [...prefs.hidden, id], shown: prefs.shown.filter((k) => k !== id) });
		},
		show(id: string) {
			const spec = widgetSpec(id);
			if (!spec || !onDashboard(id)) return;
			const m = mode();
			const prefs = layout(m);
			const shown = prefs.shown.filter((k) => k !== id);
			if (!widgetDefaultOn(spec, m)) shown.push(id);
			persist(m, { hidden: prefs.hidden.filter((k) => k !== id), shown });
		},
		snapshot(): Stored {
			const prefs = layout(mode());
			return { hidden: [...prefs.hidden].sort(), shown: [...prefs.shown].sort() };
		},
		apply(value: Stored) {
			persist(mode(), {
				hidden: [...new Set(value.hidden.filter(onDashboard))],
				shown: [...new Set(value.shown.filter(onDashboard))]
			});
		},
		reset() {
			persist(mode(), { hidden: [], shown: [] });
		},
		get hiddenWidgets(): DashboardWidgetSpec[] {
			const m = mode();
			const prefs = layout(m);
			return DASHBOARD_WIDGETS.filter(
				(w) => this.available(w) && prefs.hidden.includes(w.id) && widgetDefaultOn(w, m)
			);
		},
		get customized(): boolean {
			const prefs = layout(mode());
			return prefs.hidden.length > 0 || prefs.shown.length > 0;
		}
	};
}

export const dashboardLayout = createDashboardLayout();
