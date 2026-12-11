import { untrack } from 'svelte';
import { SvelteMap } from 'svelte/reactivity';
import { scansApi } from '$lib/api/scans';
import type { FocusedRun, Recheck, RescanCreate, RescanSchema } from '$lib/types/recheck';
import { isRecheckLive, seedKey } from '$lib/utilities/rechecks';

const POLL_MS = 3000;

class RechecksStore {
	schema = $state<RescanSchema | null>(null);
	private byScan = new SvelteMap<string, SvelteMap<string, Recheck[]>>();
	private timers = new Map<string, ReturnType<typeof setTimeout>>();
	private watchers = new Map<string, number>();
	private started = new SvelteMap<string, string>();
	private schemaPending: Promise<void> | null = null;

	async loadSchema(): Promise<void> {
		if (this.schema) return;
		this.schemaPending ??= scansApi
			.rescanSchema()
			.then((s) => {
				this.schema = s;
			})
			.catch(() => {})
			.finally(() => {
				this.schemaPending = null;
			});
		return this.schemaPending;
	}

	dimension(key: string) {
		return this.schema?.dimensions.find((d) => d.dimension === key) ?? null;
	}

	latest(scanId: string, assetKey: string): Recheck | null {
		return this.byScan.get(scanId)?.get(assetKey)?.[0] ?? null;
	}

	history(scanId: string, assetKey: string): Recheck[] {
		return this.byScan.get(scanId)?.get(assetKey) ?? [];
	}

	async load(scanId: string, projectId: string): Promise<void> {
		if (!scanId || !projectId) return;
		try {
			this.index(scanId, await scansApi.rechecks(projectId, scanId));
		} catch {
			return;
		}
		this.schedule(scanId, projectId);
	}

	async rescan(projectId: string, body: RescanCreate): Promise<FocusedRun> {
		const run = await scansApi.rescan(projectId, body);
		this.optimistic(body, run);
		for (const scan of run.scans) {
			if (!scan.parent_scan_id) continue;
			this.started.set(scan.parent_scan_id, projectId);
			this.schedule(scan.parent_scan_id, projectId, 800);
		}
		return run;
	}

	watchRescans(projectId: string): () => void {
		const ids = [...this.started].filter(([, p]) => p === projectId).map(([id]) => id);
		untrack(() => ids.forEach((id) => this.watch(id, projectId)));
		return () => ids.forEach((id) => this.unwatch(id));
	}

	watch(scanId: string, projectId: string): void {
		if (!scanId) return;
		this.watchers.set(scanId, (this.watchers.get(scanId) ?? 0) + 1);
		void this.load(scanId, projectId);
	}

	unwatch(scanId: string): void {
		const left = (this.watchers.get(scanId) ?? 0) - 1;
		if (left > 0) {
			this.watchers.set(scanId, left);
			return;
		}
		this.watchers.delete(scanId);
		this.stop(scanId);
	}

	stop(scanId: string): void {
		const timer = this.timers.get(scanId);
		if (timer) clearTimeout(timer);
		this.timers.delete(scanId);
	}

	reset(): void {
		for (const timer of this.timers.values()) clearTimeout(timer);
		this.timers.clear();
		this.watchers.clear();
		this.started.clear();
		this.byScan.clear();
		this.schema = null;
	}

	private index(scanId: string, rows: Recheck[]): void {
		const map = new SvelteMap<string, Recheck[]>();
		for (const row of rows) {
			const bucket = map.get(row.asset_key);
			if (bucket) bucket.push(row);
			else map.set(row.asset_key, [row]);
		}
		this.byScan.set(scanId, map);
	}

	private optimistic(body: RescanCreate, run: FocusedRun): void {
		const dimension = body.selection?.dimension ?? body.dimension ?? '';
		const kind = this.dimension(dimension)?.seed_kind ?? 'host';
		for (const scan of run.scans) {
			const parent = scan.parent_scan_id;
			if (!parent) continue;
			const map = new SvelteMap(this.byScan.get(parent) ?? []);
			const keys: Record<string, string> = {};
			for (const seed of scan.execution_config?.seed_assets ?? []) {
				const key = seedKey({ kind: seed.kind || kind, value: seed.value });
				if (key) keys[key[1]] = key[0];
			}
			for (const [assetKey, assetKind] of Object.entries(keys)) {
				const pending: Recheck = {
					id: scan.id,
					scan_id: scan.id,
					parent_scan_id: parent,
					dimension,
					asset_kind: assetKind,
					asset_key: assetKey,
					changed: false,
					changes: [],
					created_at: scan.created_at,
					status: scan.status,
					stage_titles: run.stage_titles,
					duration_seconds: null
				};
				map.set(assetKey, [pending, ...(map.get(assetKey) ?? [])]);
			}
			this.byScan.set(parent, map);
		}
	}

	private schedule(scanId: string, projectId: string, delay = POLL_MS): void {
		this.stop(scanId);
		const live = [...(this.byScan.get(scanId)?.values() ?? [])].some((rows) =>
			rows.some(isRecheckLive)
		);
		if (!live) this.started.delete(scanId);
		if (!live || !this.watchers.has(scanId)) return;
		this.timers.set(
			scanId,
			setTimeout(() => {
				this.timers.delete(scanId);
				void this.load(scanId, projectId);
			}, delay)
		);
	}
}

export const rechecks = new RechecksStore();
