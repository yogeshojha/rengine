import { afterEach, describe, expect, it, vi } from 'vitest';
import { InstanceMode } from '$lib/config/capabilities';
import { DASHBOARD_WIDGETS, OVERVIEW_WIDGETS } from '$lib/config/dashboard-widgets';
import { STORAGE_KEYS } from '$lib/config/storage-keys';

vi.mock('$app/environment', () => ({ browser: true }));
const { auth, projectsStore } = vi.hoisted(() => ({
	auth: { user: { id: 'owner' } },
	projectsStore: { activeProject: { id: 'east' } }
}));
vi.mock('$lib/stores/auth.svelte', () => ({ auth }));
vi.mock('$lib/stores/projects.svelte', () => ({ projectsStore }));
vi.mock('$lib/stores/capabilities.svelte', () => ({
	capabilitiesStore: { mode: 'corporate', capabilities: [] }
}));

afterEach(() => {
	projectsStore.activeProject.id = 'east';
	auth.user.id = 'owner';
	vi.unstubAllGlobals();
	vi.resetModules();
});

describe('dashboard layout', () => {
	it('keeps only the overview rows in the dashboard and its controls', async () => {
		const { dashboardLayout } = await import('./dashboard-layout.svelte');
		const visible = DASHBOARD_WIDGETS.filter((w) => dashboardLayout.visible(w.id)).map((w) => w.id);
		expect(visible.sort()).toEqual([...OVERVIEW_WIDGETS].sort());
		expect(OVERVIEW_WIDGETS).toEqual([
			'briefing',
			'metrics',
			'board',
			'geo',
			'changes',
			'distribution',
			'surface-risk',
			'remediation',
			'monitoring',
			'deadlines',
			'discovery'
		]);
	});
	it('preserves valid preferences and ignores retired cells when restoring a layout', async () => {
		const key = STORAGE_KEYS.dashboardWidgets + ':' + InstanceMode.Corporate;
		const storage = new Map([
			[
				key,
				JSON.stringify({ hidden: ['monitoring', 'activity'], shown: ['inventory', 'software'] })
			]
		]);
		vi.stubGlobal('localStorage', {
			getItem: (k: string) => storage.get(k) ?? null,
			removeItem: (k: string) => storage.delete(k),
			setItem: (k: string, v: string) => storage.set(k, v)
		});
		const { dashboardLayout } = await import('./dashboard-layout.svelte');
		expect(dashboardLayout.visible('monitoring')).toBe(false);
		expect(storage.has(key)).toBe(false);
		projectsStore.activeProject.id = 'west';
		expect(dashboardLayout.visible('monitoring')).toBe(true);
		projectsStore.activeProject.id = 'east';
		expect(dashboardLayout.visible('inventory')).toBe(false);
		expect(dashboardLayout.hiddenWidgets.map((w) => w.id)).toEqual(['monitoring']);
		dashboardLayout.show('monitoring');
		expect(dashboardLayout.customized).toBe(false);
		dashboardLayout.reset();
		expect(dashboardLayout.visible('monitoring')).toBe(true);
		expect(dashboardLayout.visible('software')).toBe(false);
	});
});

it('restores the saved widget selection without reviving obsolete cells', async () => {
	const { dashboardLayout } = await import('./dashboard-layout.svelte');
	dashboardLayout.hide('geo');
	const layout = dashboardLayout.snapshot();
	dashboardLayout.reset();
	expect(dashboardLayout.visible('geo')).toBe(true);
	dashboardLayout.apply({ ...layout, shown: ['activity'] });
	expect(dashboardLayout.visible('geo')).toBe(false);
	expect(dashboardLayout.snapshot()).toEqual(layout);
});

it('keeps saved views and resets isolated by user and project after reload', async () => {
	const storage = new Map<string, string>();
	vi.stubGlobal('localStorage', {
		getItem: (key: string) => storage.get(key) ?? null,
		setItem: (key: string, value: string) => storage.set(key, value)
	});
	const { dashboardLayout } = await import('./dashboard-layout.svelte');
	dashboardLayout.apply({ hidden: ['board'], shown: [] });
	projectsStore.activeProject.id = 'west';
	expect(dashboardLayout.visible('board')).toBe(true);
	dashboardLayout.hide('geo');
	projectsStore.activeProject.id = 'east';
	expect(dashboardLayout.visible('geo')).toBe(true);
	auth.user.id = 'reader';
	expect(dashboardLayout.visible('board')).toBe(true);
	dashboardLayout.reset();
	auth.user.id = 'owner';
	vi.resetModules();
	const { dashboardLayout: restored } = await import('./dashboard-layout.svelte');
	expect(restored.visible('board')).toBe(false);
	projectsStore.activeProject.id = 'west';
	expect(restored.snapshot().hidden).toEqual(['geo']);
});
