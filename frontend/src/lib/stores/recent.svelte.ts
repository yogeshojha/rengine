import { STORAGE_KEYS } from '$lib/config/storage-keys';
import { SURFACE_ORDER, type SurfaceDimension } from '$lib/config/surface';

const VISIT_LIMIT = 8;
const SEARCH_LIMIT = 6;

export type VisitKind = 'target' | 'scan';

export interface Visit {
	kind: VisitKind;
	id: string;
	label: string;
}

export interface RecentSearch {
	dimension: SurfaceDimension;
	query: string;
}

// Legacy query keys have no owner and must not be attributed to the next signed-in user.
export function historyKey(base: string, user?: string, project?: string) {
	return user && project ? [base, user, project].join(':') : null;
}

function read(key: string | null): unknown[] {
	if (!key) return [];
	try {
		const data: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
		return Array.isArray(data) ? data : [];
	} catch {
		return [];
	}
}

function write(key: string | null, entries: unknown[]) {
	if (!key) return;
	try {
		localStorage.setItem(key, JSON.stringify(entries));
	} catch {
		/* Storage is optional. */
	}
}

function opened(user: string, project: string) {
	return read(historyKey(STORAGE_KEYS.paletteRecents, user, project)).filter(
		(v): v is Visit =>
			!!v &&
			typeof v === 'object' &&
			'kind' in v &&
			(v.kind === 'target' || v.kind === 'scan') &&
			'id' in v &&
			typeof v.id === 'string' &&
			'label' in v &&
			typeof v.label === 'string'
	);
}

function queries(key: string | null) {
	return read(key).filter((v): v is string => typeof v === 'string');
}

export const recent = {
	opened,
	queries,
	write,
	record(user: string, project: string, entry: Visit) {
		if (!user || !project || !entry.id || !entry.label) return;
		const visits = opened(user, project);
		const next = [entry, ...visits.filter((v) => v.kind !== entry.kind || v.id !== entry.id)].slice(
			0,
			VISIT_LIMIT
		);
		write(historyKey(STORAGE_KEYS.paletteRecents, user, project), next);
	},
	searches(user: string, project: string): RecentSearch[] {
		const lanes = SURFACE_ORDER.map((spec) => ({
			dimension: spec.key,
			queries: queries(historyKey(spec.recentsKey, user, project))
		}));
		const out: RecentSearch[] = [];
		const depth = Math.max(0, ...lanes.map((l) => l.queries.length));
		for (let i = 0; i < depth && out.length < SEARCH_LIMIT; i++) {
			for (const lane of lanes) {
				if (out.length === SEARCH_LIMIT) break;
				const query = lane.queries[i];
				if (query && !out.some((r) => r.query === query))
					out.push({ dimension: lane.dimension, query });
			}
		}
		return out;
	},
	reset(user?: string, project?: string) {
		const bases = [STORAGE_KEYS.paletteRecents, ...SURFACE_ORDER.map((spec) => spec.recentsKey)];
		try {
			for (const key of Object.keys(localStorage)) {
				if (
					bases.some(
						(base) =>
							key === base ||
							(user &&
								(project
									? key === historyKey(base, user, project)
									: key.startsWith(base + ':' + user + ':')))
					)
				)
					localStorage.removeItem(key);
			}
		} catch {
			/* Storage is optional. */
		}
	}
};
