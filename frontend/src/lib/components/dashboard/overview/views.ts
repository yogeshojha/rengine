import { STORAGE_KEYS } from '$lib/config/storage-keys';
import { DASHBOARD_WINDOWS } from '$lib/types/dashboard';
import { scopeFromParams } from '$lib/utilities/dashboard-scope';
import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
import { dashboardStore } from '$lib/stores/dashboard.svelte';
import type { TargetScope } from '$lib/utilities/surface-scope';
import { toast } from 'svelte-sonner';

export const viewKey = (user: string, project: string) =>
	[STORAGE_KEYS.dashboardViews, user, project].join(':');

export function applyView(query: string, onScope: (scope: TargetScope) => void) {
	try {
		const { scope, period, layout } = JSON.parse(query);
		const win = DASHBOARD_WINDOWS.find((w) => w.key === period);
		if (
			typeof scope !== 'string' ||
			!win ||
			!Array.isArray(layout?.hidden) ||
			!Array.isArray(layout.shown)
		)
			throw new Error();
		const next = scopeFromParams(new URLSearchParams(scope));
		dashboardLayout.apply(layout);
		dashboardStore.setWindow(win.key);
		onScope(next);
	} catch {
		toast.error('This view is no longer available. Save a new view to replace it.');
	}
}
