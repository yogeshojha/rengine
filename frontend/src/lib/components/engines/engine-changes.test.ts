import { describe, expect, it } from 'vitest';
import { groupChanges } from './engine-changes';
import type { EngineCatalog } from '$lib/types/scan-engine';

const catalog = {
	stages: [
		{
			name: 'port_scan',
			title: 'Port scan',
			fields: [{ name: 'profile', title: 'Ports', option_labels: { 'top-1000': 'Top 1,000' } }]
		}
	]
} as unknown as EngineCatalog;

describe('groupChanges', () => {
	it('puts engine fields first and labels the intensity', () => {
		const [engine] = groupChanges(
			[
				{ stage: 'port_scan', field: 'enabled', before: false, after: true },
				{ stage: null, field: 'intensity', before: 'normal', after: 'passive' },
				{ stage: null, field: 'description', before: '', after: 'Quiet' }
			],
			catalog
		);
		expect(engine).toEqual({
			key: '',
			title: 'Engine',
			state: null,
			rows: [
				{ key: 'intensity', label: 'Intensity', before: 'Normal', after: 'Passive' },
				{ key: 'description', label: 'Description', before: 'None', after: 'Quiet' }
			]
		});
	});

	it('reads a stage toggle as its state and titles the other settings', () => {
		const groups = groupChanges(
			[
				{ stage: 'port_scan', field: 'enabled', before: false, after: true },
				{ stage: 'port_scan', field: 'profile', before: 'exposure', after: 'top-1000' },
				{ stage: 'unknown_stage', field: 'words', before: ['a'], after: [] }
			],
			catalog
		);
		expect(groups).toEqual([
			{
				key: 'port_scan',
				title: 'Port scan',
				state: 'on',
				rows: [{ key: 'profile', label: 'Ports', before: 'exposure', after: 'Top 1,000' }]
			},
			{
				key: 'unknown_stage',
				title: 'unknown_stage',
				state: null,
				rows: [{ key: 'words', label: 'words', before: 'a', after: 'None' }]
			}
		]);
	});
});
