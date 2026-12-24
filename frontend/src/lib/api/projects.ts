import { api } from './client';
import type { Project, ProjectCreate } from '$lib/types/project';

export const projectsApi = {
	list: (): Promise<Project[]> => api.get<Project[]>('/projects'),

	rename: (id: string, name: string) =>
		api.patch<Project>(`/projects/${encodeURIComponent(id)}`, { name }),

	create: (data: ProjectCreate): Promise<Project> => {
		return api.post<Project>('/projects', data);
	}
};
