export interface SavedView {
	name: string;
	query: string;
}

export function readViews(key: string): SavedView[] {
	try {
		const values: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
		if (!Array.isArray(values)) return [];
		const unique = new Map<string, SavedView>();
		for (const view of values) {
			if (typeof view?.name === 'string' && view.name.trim() && typeof view.query === 'string')
				unique.set(view.name, view);
		}
		return [...unique.values()];
	} catch {
		return [];
	}
}
