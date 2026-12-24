import { projectsApi } from '$lib/api/projects';
import type { Project } from '$lib/types/project';
import { STORAGE_KEYS } from '$lib/config/storage-keys';
import { toast } from 'svelte-sonner';

function getStoredActiveProjectSlug(): string | null {
	if (typeof window === 'undefined') return null;
	try {
		return localStorage.getItem(STORAGE_KEYS.activeProjectSlug);
	} catch {
		return null;
	}
}

function createProjectsStore() {
	let projects = $state<Project[]>([]);
	let activeProject = $state<Project | null>(null);
	let isLoading = $state(false);
	let error = $state<string | null>(null);
	let loadError = $state<string | null>(null);
	let hasFetched = $state(false);
	let reconciling: Promise<void> | null = null;

	// An older list request must not overwrite a create, rename or sign-out.
	function invalidateList() {
		reconciling = null;
	}

	function forgetStoredSlug() {
		try {
			if (typeof window !== 'undefined') localStorage.removeItem(STORAGE_KEYS.activeProjectSlug);
		} catch {
			// Storage is unavailable.
		}
	}

	return {
		get projects() {
			return projects;
		},
		get activeProject() {
			return activeProject;
		},
		get isLoading() {
			return isLoading;
		},
		get error() {
			return error;
		},
		/** Why the project list did not load; kept while a retry is in flight. */
		get loadError() {
			return loadError;
		},
		get hasFetched() {
			return hasFetched;
		},

		async fetchProjects() {
			if (hasFetched || isLoading) return;

			isLoading = true;
			error = null;

			try {
				projects = await projectsApi.list();
				hasFetched = true;
				loadError = null;

				const storedSlug = activeProject?.slug ?? getStoredActiveProjectSlug();

				if (storedSlug) {
					const restoredProject = projects.find((p) => p.slug === storedSlug);
					if (restoredProject) {
						activeProject = restoredProject;
					} else {
						forgetStoredSlug();
						activeProject = null;
						if (projects.length > 0) this.setActiveProject(projects[0]);
					}
				} else if (projects.length > 0) {
					activeProject = projects[0];
				}
			} catch (e) {
				error = e instanceof Error ? e.message : 'Projects not loaded';
				loadError = error;
			} finally {
				isLoading = false;
			}
		},

		async refresh() {
			invalidateList();
			hasFetched = false;
			projects = [];
			await this.fetchProjects();
		},

		/** Re-read the list and drop an active project it no longer holds. */
		reconcile({ force = false } = {}): Promise<void> {
			if (!hasFetched) return Promise.resolve();
			if (reconciling && !force) return reconciling;
			const pending = projectsApi
				.list()
				.then((listed) => {
					if (pending !== reconciling) return;
					projects = listed;
					const kept = listed.find((p) => p.id === activeProject?.id);
					if (kept && activeProject) {
						// Refresh counts without making consumers think the active project changed.
						Object.assign(activeProject, kept);
						return;
					}
					forgetStoredSlug();
					activeProject = null;
					if (listed.length) this.setActiveProject(listed[0]);
				})
				.catch(() => {})
				.finally(() => {
					if (pending === reconciling) invalidateList();
				});
			reconciling = pending;
			return pending;
		},

		setActiveProject(project: Project) {
			const previousProject = activeProject;
			activeProject = project;
			if (typeof window === 'undefined') return;
			try {
				localStorage.setItem(STORAGE_KEYS.activeProjectSlug, project.slug);
			} catch {
				// Keep the in-memory selection when storage is unavailable.
			}

			if (previousProject && previousProject.slug !== project.slug) {
				toast.info(`Switched to project "${project.name}"`);
			}
		},

		async createProject(name: string): Promise<Project | null> {
			error = null;

			try {
				const newProject = await projectsApi.create({ name });
				invalidateList();
				projects = [newProject, ...projects];
				return newProject;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Project not created';
				return null;
			}
		},

		async renameProject(id: string, name: string) {
			const updated = await projectsApi.rename(id, name);
			invalidateList();
			projects = projects.map((p) => (p.id === id ? updated : p));
			if (activeProject?.id === id) activeProject = updated;
		},

		clear() {
			invalidateList();
			projects = [];
			activeProject = null;
			error = null;
			loadError = null;
			hasFetched = false;
			forgetStoredSlug();
		}
	};
}

export const projectsStore = createProjectsStore();
