import { describe, expect, it } from 'vitest';
import { buildCommands, type PaletteContext } from './command-palette';
import { Capability } from './capabilities';
import { Feature } from './features';
import { DASHBOARD_WIDGETS, widgetAvailable } from './dashboard-widgets';
import type { ScanRead } from '$lib/types/scan';

const noop = () => {};

function context(held: readonly Feature[], liveScans: ScanRead[] = []): PaletteContext {
	return {
		scope: { kind: 'project', label: 'Acme', scanId: null, targetId: null, targetValue: null },
		liveScans,
		projects: [],
		activeProjectId: 'p',
		pathname: '/dashboard',
		recentProjects: [],
		has: () => true,
		may: (feature) => held.includes(feature),
		isAdmin: false,
		actions: {
			go: noop,
			addTarget: noop,
			startScan: noop,
			pause: noop,
			resume: noop,
			cancel: noop,
			cancelAll: noop,
			copyLink: noop,
			switchProject: noop,
			setTheme: noop
		}
	};
}

const ids = (held: readonly Feature[], live: ScanRead[] = []) =>
	buildCommands(context(held, live)).map((c) => c.id);

const running = {
	id: 's1',
	status: 'running',
	engine_name: 'Default',
	execution_config: { target_value: 'acme.com' }
} as unknown as ScanRead;

describe('palette commands by feature', () => {
	it('drops the run commands without Scanning', () => {
		expect(ids([Feature.SCANS], [running])).toEqual(
			expect.arrayContaining(['scan:start', 'scan:pause:s1', 'scan:cancel:s1'])
		);
		const without = ids([], [running]);
		expect(without.some((id) => id.startsWith('scan:'))).toBe(false);
	});

	it('drops the create commands the account lacks', () => {
		expect(ids([Feature.TARGETS])).toContain('create:target');
		expect(ids([Feature.TARGETS])).not.toContain('create:engine');
		expect(ids([Feature.SCAN_SETUP])).toEqual(
			expect.arrayContaining(['create:engine', 'create:context'])
		);
		expect(ids([]).some((id) => id.startsWith('create:'))).toBe(false);
	});

	it('drops the pages the account lacks', () => {
		expect(ids([])).not.toContain('page:reports');
		expect(ids([])).not.toContain('page:bounty-hub');
		expect(ids([Feature.REPORTING, Feature.BOUNTY_HUB])).toEqual(
			expect.arrayContaining(['page:reports', 'page:bounty-hub', 'page:bounty-hub-settings'])
		);
		expect(ids([])).toContain('page:dashboard');
	});
});

describe('dashboard widgets by feature', () => {
	it('keeps the program cells for a Bounty Hub holder alone', () => {
		const caps = [Capability.BOUNTY_PROGRAMS, Capability.PROGRAM_WATCHES];
		for (const id of ['programs', 'watches']) {
			const spec = DASHBOARD_WIDGETS.find((w) => w.id === id);
			expect(spec).toBeDefined();
			if (!spec) continue;
			expect(widgetAvailable(spec, caps, [Feature.BOUNTY_HUB])).toBe(true);
			expect(widgetAvailable(spec, caps, [])).toBe(false);
		}
		const inventory = DASHBOARD_WIDGETS.find((w) => w.id === 'inventory');
		expect(inventory && widgetAvailable(inventory, caps, [])).toBe(true);
	});
});
