import { afterEach, expect, it, vi } from 'vitest';
import { projectsApi } from '$lib/api/projects';
import { projectsStore } from './projects.svelte';
import type { Project } from '$lib/types/project';

vi.mock('$lib/api/projects', () => ({ projectsApi: { list: vi.fn(), rename: vi.fn() } }));
vi.mock('svelte-sonner', () => ({ toast: { info: vi.fn() } }));
const project: Project = {
	id: 'project-1',
	slug: 'northstar',
	name: 'Northstar',
	created_at: '2026-12-24T00:00:00Z',
	is_active: true,
	created_by: 'owner',
	target_count: 2
};
afterEach(() => {
	projectsStore.clear();
	vi.resetAllMocks();
});

async function withPendingRefresh() {
	vi.mocked(projectsApi.list).mockResolvedValueOnce([{ ...project }]);
	await projectsStore.fetchProjects();
	let complete!: (rows: Project[]) => void;
	vi.mocked(projectsApi.list).mockReturnValueOnce(
		new Promise((resolve) => {
			complete = resolve;
		})
	);
	const pending = projectsStore.reconcile();
	return async () => {
		complete([{ ...project }]);
		await pending;
	};
}

it('a delayed menu refresh cannot discard an inventory change', async () => {
	const finish = await withPendingRefresh();
	const original = projectsStore.activeProject;
	vi.mocked(projectsApi.list).mockResolvedValueOnce([{ ...project, target_count: 3 }]);
	await projectsStore.reconcile({ force: true });
	await finish();
	expect(projectsStore.activeProject).toBe(original);
	expect(projectsStore.activeProject?.target_count).toBe(3);
	expect(projectsStore.projects[0].target_count).toBe(3);
});
it('keeps the new display name if an old project list arrives after a rename', async () => {
	const finish = await withPendingRefresh();
	vi.mocked(projectsApi.rename).mockResolvedValueOnce({ ...project, name: 'Operations' });
	await projectsStore.renameProject(project.id, 'Operations');
	await finish();
	expect(projectsStore.activeProject?.name).toBe('Operations');
	expect(projectsStore.projects[0].name).toBe('Operations');
});
it('drops late project data on sign-out', async () => {
	const finish = await withPendingRefresh();
	projectsStore.clear();
	await finish();
	expect(projectsStore.projects).toEqual([]);
	expect(projectsStore.activeProject).toBeNull();
});
