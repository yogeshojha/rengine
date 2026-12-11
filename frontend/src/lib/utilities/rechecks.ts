import { formatCount } from '$lib/utilities/numbers';
import type {
	FocusedRun,
	Recheck,
	RecheckChange,
	RescanCreate,
	RescanSchema,
	SeedSelection
} from '$lib/types/recheck';
import type { SeedKind } from '$lib/types/target';
import { isLiveStatus } from '$lib/utilities/scan-status';

const IPV4 = /^\d{1,3}(\.\d{1,3}){3}$/;

/** Mirrors shared/services/recheck.py:seed_key. */
export function seedKey(seed: { kind?: string; value?: string }): [SeedKind, string] | null {
	const value = (seed.value ?? '').trim();
	if (!value) return null;
	if (seed.kind === 'url') {
		let host: string;
		try {
			host = new URL(value).hostname.toLowerCase().replace(/\.+$/, '');
		} catch {
			return null;
		}
		if (!host) return null;
		if (host.startsWith('[')) return ['address', host.slice(1, -1)];
		return [IPV4.test(host) ? 'address' : 'host', host];
	}
	if (seed.kind === 'host' || seed.kind === 'address') return [seed.kind, value];
	return null;
}

export const isRecheckLive = (r: Recheck): boolean => isLiveStatus(r.status);

export const recheckFailed = (r: Recheck): boolean => r.status === 'failed';

export const recheckPaused = (r: Recheck): boolean => r.status === 'paused';

export const realChanges = (r: Recheck): RecheckChange[] => r.changes.filter((c) => !c.untested);

function phrase(c: RecheckChange): string {
	const label = c.label.toLowerCase();
	if (c.before && c.after) return `${label} ${c.before} → ${c.after}`;
	if (c.after) return `${label} ${c.after}`;
	return `no ${label}`;
}

export function recheckLabel(r: Recheck): string {
	if (isRecheckLive(r)) return 'rechecking';
	if (recheckFailed(r)) return 'recheck failed';
	if (recheckPaused(r)) return 'recheck paused';
	if (!r.changed) return 'unchanged';
	const changes = realChanges(r);
	const status = changes.find((c) => c.field === 'http_status');
	if (status) return status.after ? `now ${status.after}` : 'no answer';
	if (changes.length === 1) return phrase(changes[0]);
	return `${changes.length} changes`;
}

export function recheckTone(r: Recheck): 'live' | 'changed' | 'quiet' | 'failed' {
	if (isRecheckLive(r)) return 'live';
	if (recheckFailed(r)) return 'failed';
	if (recheckPaused(r)) return 'quiet';
	return r.changed ? 'changed' : 'quiet';
}

export function selectionLabel(search: string, filters: string[]): string {
	const parts = [search.trim(), ...filters].filter(Boolean);
	return parts.length ? parts.join(' · ') : 'No filter';
}

export function runStarted(run: FocusedRun): string {
	const n = run.asset_count;
	return `Rechecking ${formatCount(n)} ${n === 1 ? run.noun : run.noun_plural}`;
}

export function cappedLabel(run: { asset_count: number; matched: number | null }): string {
	return run.matched === null
		? `Capped at ${formatCount(run.asset_count)}`
		: `Capped at ${formatCount(run.asset_count)} of ${formatCount(run.matched)}`;
}

export function runDescription(run: FocusedRun): string {
	const parts: string[] = [];
	if (run.target_count > 1) parts.push(`${run.target_count} targets`);
	if (run.capped) parts.push(cappedLabel(run));
	return parts.join(' · ');
}

export const MAX_RUN_TEMPLATES = 50;

export async function startRescan(
	projectId: string,
	selection: SeedSelection,
	body: Omit<RescanCreate, 'selection'> = {}
): Promise<boolean> {
	const { rechecks } = await import('$lib/stores/rechecks.svelte');
	const { toast } = await import('svelte-sonner');
	try {
		const run = await rechecks.rescan(projectId, { ...body, selection });
		toast.success(runStarted(run), { description: runDescription(run) });
		return true;
	} catch (e) {
		toast.error(e instanceof Error ? e.message : 'Rescan not started');
		return false;
	}
}

export function stagesForDimension(
	schema: RescanSchema | null,
	dimension: string
): readonly string[] {
	return schema?.dimensions.find((d) => d.dimension === dimension)?.default_stages ?? [];
}

export function seedKindFor(schema: RescanSchema | null, dimension: string): string {
	return schema?.dimensions.find((d) => d.dimension === dimension)?.seed_kind ?? 'host';
}
