import { describe, expect, it } from 'vitest';
import { applyEngineChanges, parse } from './engine-yaml';
import type { EngineChange } from '$lib/types/ask';

const source = [
	'# header',
	'name: Recon # note',
	'intensity: normal',
	'stages:',
	'  port_scan:',
	'    enabled: false # off',
	'    profile: exposure',
	''
].join('\n');

function change(stage: string | null, field: string, after: unknown): EngineChange {
	return { stage, field, before: null, after };
}

describe('applyEngineChanges', () => {
	it('sets stage fields and keeps comments', () => {
		const next = applyEngineChanges(source, [
			change('port_scan', 'enabled', true),
			change('port_scan', 'profile', 'top-1000')
		]);
		expect(next).toContain('# header');
		expect(next).toContain('# note');
		expect(next).toContain('# off');
		expect(parse(next!).toJS().stages.port_scan).toEqual({ enabled: true, profile: 'top-1000' });
	});

	it('adds a stage and a list the document does not hold', () => {
		const next = applyEngineChanges(source, [
			change('subdomain_discovery', 'passive_tools', ['subfinder', 'amass'])
		]);
		expect(parse(next!).toJS().stages.subdomain_discovery).toEqual({
			passive_tools: ['subfinder', 'amass']
		});
	});

	it('creates the stages mapping when it is absent', () => {
		const next = applyEngineChanges('name: Recon\n', [change('screenshot', 'enabled', false)]);
		expect(parse(next!).toJS()).toEqual({
			name: 'Recon',
			stages: { screenshot: { enabled: false } }
		});
	});

	it('places a new description after the name and removes an emptied one', () => {
		const added = applyEngineChanges(source, [
			change(null, 'description', 'Ports: top 1000'),
			change(null, 'name', 'Port sweep'),
			change(null, 'intensity', 'aggressive')
		])!;
		expect(Object.keys(parse(added).toJS())).toEqual([
			'name',
			'description',
			'intensity',
			'stages'
		]);
		expect(parse(added).toJS()).toMatchObject({
			name: 'Port sweep',
			description: 'Ports: top 1000',
			intensity: 'aggressive'
		});
		const removed = applyEngineChanges(added, [change(null, 'description', '')])!;
		expect(parse(removed).toJS()).not.toHaveProperty('description');
	});

	it.each(['name: [', '[]', 'name: x\nstages: 3\n'])('refuses %j', (bad) => {
		expect(applyEngineChanges(bad, [change('port_scan', 'enabled', true)])).toBeNull();
	});
});
