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
import { coerceInstanceMode, type InstanceMode } from '$lib/config/capabilities';
import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
import { auth } from '$lib/stores/auth.svelte';
import { projectsStore } from '$lib/stores/projects.svelte';
import { SvelteSet } from 'svelte/reactivity';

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
	const layouts: Record<string, { hidden: SvelteSet<string>; shown: SvelteSet<string> }> = {};

	function ensure(mode: InstanceMode) {
		const id = key(mode);
		const cached = layouts[id ?? mode];
		if (cached) return cached;
		const stored = read(id, mode);
		const sets = { hidden: new SvelteSet(stored.hidden), shown: new SvelteSet(stored.shown) };
		layouts[id ?? mode] = sets;
		return sets;
	}

	function persist(mode: InstanceMode) {
		const sets = ensure(mode);
		write(key(mode), { hidden: [...sets.hidden], shown: [...sets.shown] });
	}

	const mode = () => coerceInstanceMode(capabilitiesStore.mode);

	return {
		available(spec: DashboardWidgetSpec): boolean {
			return (
				onDashboard(spec.id) &&
				widgetAvailable(spec, capabilitiesStore.capabilities, auth.user?.effective_features ?? [])
			);
		},
		visible(id: string): boolean {
			const spec = widgetSpec(id);
			if (!spec) return false;
			const m = mode();
			if (!this.available(spec)) return false;
			const sets = ensure(m);
			if (sets.hidden.has(id)) return false;
			if (sets.shown.has(id)) return true;
			return widgetDefaultOn(spec, m);
		},
		hide(id: string) {
			if (!onDashboard(id)) return;
			const m = mode();
			const sets = ensure(m);
			sets.hidden.add(id);
			sets.shown.delete(id);
			persist(m);
		},
		show(id: string) {
			if (!onDashboard(id)) return;
			const m = mode();
			const sets = ensure(m);
			sets.hidden.delete(id);
			const spec = widgetSpec(id);
			if (spec && !widgetDefaultOn(spec, m)) sets.shown.add(id);
			persist(m);
		},
		snapshot(): Stored {
			const sets = ensure(mode());
			return { hidden: [...sets.hidden].sort(), shown: [...sets.shown].sort() };
		},
		apply(value: Stored) {
			const m = mode();
			const sets = ensure(m);
			sets.hidden.clear();
			sets.shown.clear();
			for (const id of value.hidden.filter(onDashboard)) sets.hidden.add(id);
			for (const id of value.shown.filter(onDashboard)) sets.shown.add(id);
			persist(m);
		},
		reset() {
			const m = mode();
			const sets = ensure(m);
			sets.hidden.clear();
			sets.shown.clear();
			persist(m);
		},
		get hiddenWidgets(): DashboardWidgetSpec[] {
			const m = mode();
			const sets = ensure(m);
			return DASHBOARD_WIDGETS.filter(
				(w) => this.available(w) && sets.hidden.has(w.id) && widgetDefaultOn(w, m)
			);
		},
		get customized(): boolean {
			const sets = ensure(mode());
			return sets.hidden.size > 0 || sets.shown.size > 0;
		}
	};
}

export const dashboardLayout = createDashboardLayout();
