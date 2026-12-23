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
			hasFetched = false;
			projects = [];
			await this.fetchProjects();
		},

		/** Re-read the list and drop an active project it no longer holds. */
		reconcile(): Promise<void> {
			if (!hasFetched) return Promise.resolve();
			reconciling ??= projectsApi
				.list()
				.then((listed) => {
					projects = listed;
					const kept = listed.find((p) => p.id === activeProject?.id);
					if (kept) {
						activeProject = kept;
						return;
					}
					forgetStoredSlug();
					activeProject = null;
					if (listed.length) this.setActiveProject(listed[0]);
				})
				.catch(() => {})
				.finally(() => (reconciling = null));
			return reconciling;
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
				projects = [newProject, ...projects];
				return newProject;
			} catch (e) {
				error = e instanceof Error ? e.message : 'Project not created';
				return null;
			}
		},

		clear() {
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
