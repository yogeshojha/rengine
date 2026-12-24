import { afterEach, describe, expect, it, vi } from 'vitest';
import { projectGroups, rememberProject } from './project-groups';
import type { Project } from '$lib/types/project';

const projects = ['West', 'Northstar', 'Alpha', 'South'].map(
	(name, i): Project => ({
		id: String(i),
		name,
		slug: 'workspace-' + i,
		target_count: i,
		created_at: '2026-12-24T00:00:00Z',
		created_by: 'admin',
		is_active: true
	})
);
afterEach(() => vi.unstubAllGlobals());

describe('Project switcher', () => {
	it('keeps the last two distinct project IDs for each user in this browser', () => {
		const values = new Map<string, string>();
		vi.stubGlobal('localStorage', {
			getItem: (key: string) => values.get(key),
			setItem: (key: string, value: string) => values.set(key, value)
		});
		rememberProject('a', '1');
		rememberProject('a', '2');
		expect(rememberProject('b', '3')).toEqual(['3']);
		expect(rememberProject('a', '1')).toEqual(['1', '2']);
		expect(rememberProject('a', '3')).toEqual(['3', '1']);
	});
	it('omits revoked projects and shows every accessible project once', () => {
		const groups = projectGroups(projects, ['removed', '1'], '');
		expect(groups.map((g) => g.items.map((p) => p.name))).toEqual([
			['Northstar'],
			['Alpha', 'South', 'West']
		]);
	});
	it('searches names and stable slugs without duplicate recent results', () => {
		expect(projectGroups(projects, ['1'], ' STAR ')).toEqual([
			{ title: 'Search results', items: [projects[1]] }
		]);
		expect(projectGroups(projects, [], 'workspace-0')[0].items).toEqual([projects[0]]);
		expect(projectGroups(projects, ['1'], 'missing')).toEqual([]);
	});
	it('keeps switching available with blocked browser storage', () => {
		vi.stubGlobal('localStorage', undefined);
		expect(rememberProject('a', '2')).toEqual(['2']);
	});
});
