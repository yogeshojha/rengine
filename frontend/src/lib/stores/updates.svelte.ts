import { updatesApi } from '$lib/api/updates';
import { UpdateStatus, UPDATE_REFRESH_MS } from '$lib/config/updates';
import type { AvailableUpdate, Updates } from '$lib/types/updates';

function createUpdatesStore() {
	let current = $state<Updates | null>(null);
	let checking = $state(false);
	let open = $state(false);
	let fetchedAt = 0;
	let pending: Promise<void> | null = null;
	let seq = 0;

	const available = $derived<AvailableUpdate | null>(
		current && current.status === UpdateStatus.AVAILABLE && current.latest
			? (current as AvailableUpdate)
			: null
	);

	return {
		get current() {
			return current;
		},
		get available() {
			return available;
		},
		get checking() {
			return checking;
		},
		get open() {
			return open && available !== null;
		},

		async fetch(force = false): Promise<void> {
			if (!force && fetchedAt && Date.now() - fetchedAt < UPDATE_REFRESH_MS) return;
			if (pending) return pending;
			const my = ++seq;
			const request = updatesApi
				.get()
				.then(
					(res) => {
						if (my !== seq) return;
						current = res;
						fetchedAt = Date.now();
					},
					() => {}
				)
				.finally(() => {
					if (pending === request) pending = null;
				});
			pending = request;
			return request;
		},

		async check(): Promise<Updates> {
			checking = true;
			const my = ++seq;
			try {
				const res = await updatesApi.check();
				if (my === seq) {
					current = res;
					fetchedAt = Date.now();
				}
				return res;
			} finally {
				checking = false;
			}
		},

		show() {
			open = true;
		},
		hide() {
			open = false;
		},

		reset() {
			seq++;
			current = null;
			checking = false;
			open = false;
			fetchedAt = 0;
			pending = null;
		}
	};
}

export const updates = createUpdatesStore();
