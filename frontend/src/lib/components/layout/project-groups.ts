import type { Project } from '$lib/types/project';
import { STORAGE_KEYS } from '$lib/config/storage-keys';

const RECENT_LIMIT = 2;

export function recentProjectIds(userId: string): string[] {
	const key = STORAGE_KEYS.recentProjects + ':' + userId;
	let previous: string[] = [];
	try {
		const stored: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
		if (Array.isArray(stored)) previous = stored.filter((v) => typeof v === 'string');
	} catch {
		// The active project is still available when browser storage is disabled.
	}
	return previous.slice(0, RECENT_LIMIT);
}
export function rememberProject(userId: string, projectId: string): string[] {
	const key = STORAGE_KEYS.recentProjects + ':' + userId;
	const recent = [...new Set([projectId, ...recentProjectIds(userId)])].slice(0, RECENT_LIMIT);
	try {
		localStorage.setItem(key, JSON.stringify(recent));
	} catch {
		/* Storage may be read-only. */
	}
	return recent;
}

export function projectGroups(projects: Project[], recentIds: string[], search: string) {
	const query = search.trim().toLowerCase();
	const sorted = projects.slice().sort((a, b) => a.name.localeCompare(b.name));
	if (query) {
		const items = sorted.filter(
			(p) => p.name.toLowerCase().includes(query) || p.slug.toLowerCase().includes(query)
		);
		return items.length ? [{ title: 'Search results', items }] : [];
	}
	// Only display projects from the current access list, even when membership changes.
	const recent = recentIds.flatMap((id) => projects.filter((p) => p.id === id));
	const others = sorted.filter((p) => !recentIds.includes(p.id));
	return [
		{ title: 'Recent', items: recent },
		{ title: recent.length ? 'Other projects' : 'Projects', items: others }
	].filter((g) => g.items.length);
}
