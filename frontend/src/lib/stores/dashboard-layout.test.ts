import { afterEach, describe, expect, it, vi } from 'vitest';
import { InstanceMode } from '$lib/config/capabilities';
import { DASHBOARD_WIDGETS, OVERVIEW_WIDGETS } from '$lib/config/dashboard-widgets';
import { STORAGE_KEYS } from '$lib/config/storage-keys';

vi.mock('$app/environment', () => ({ browser: true }));
vi.mock('$lib/stores/auth.svelte', () => ({ auth: { user: null } }));
vi.mock('$lib/stores/capabilities.svelte', () => ({
	capabilitiesStore: { mode: 'corporate', capabilities: [] }
}));

afterEach(() => {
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
			getItem: (k: string) => storage.get(k),
			setItem: (k: string, v: string) => storage.set(k, v)
		});
		const { dashboardLayout } = await import('./dashboard-layout.svelte');
		expect(dashboardLayout.visible('monitoring')).toBe(false);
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
