<script lang="ts">
	import { toast } from 'svelte-sonner';
	import SavedViewsMenu from '$lib/components/saved-views-menu.svelte';
	import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
	import { dashboardStore as store } from '$lib/stores/dashboard.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import { DASHBOARD_WINDOWS } from '$lib/types/dashboard';
	import { scopeFromParams, scopeToParams } from '$lib/utilities/dashboard-scope';
	import type { TargetScope } from '$lib/utilities/surface-scope';

	let { projectId, onScope }: { projectId: string; onScope: (next: TargetScope) => void } =
		$props();
	const key = $derived([STORAGE_KEYS.dashboardViews, auth.user?.id, projectId].join(':'));
	const currentQuery = $derived(
		JSON.stringify({
			scope: scopeToParams(new URLSearchParams(), store.scope).toString(),
			period: store.window,
			layout: dashboardLayout.snapshot()
		})
	);
	function apply(query: string) {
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
			store.setWindow(win.key);
			onScope(next);
		} catch {
			toast.error('This view is no longer available. Save a new view to replace it.');
		}
	}
</script>

{#key key}<SavedViewsMenu
		storageKey={key}
		{currentQuery}
		onApply={apply}
		placeholder="Weekly review"
		description="Save the current filters, period and widget layout for this project in this browser."
	/>{/key}
