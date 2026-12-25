<script lang="ts">
	import { applyView, viewKey } from './views';
	import SavedViewsMenu from '$lib/components/saved-views-menu.svelte';
	import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';
	import { dashboardStore as store } from '$lib/stores/dashboard.svelte';
	import { auth } from '$lib/stores/auth.svelte';

	import { scopeToParams } from '$lib/utilities/dashboard-scope';
	import type { TargetScope } from '$lib/utilities/surface-scope';

	let { projectId, onScope }: { projectId: string; onScope: (next: TargetScope) => void } =
		$props();
	const key = $derived(viewKey(auth.user?.id ?? '', projectId));
	const currentQuery = $derived(
		JSON.stringify({
			scope: scopeToParams(new URLSearchParams(), store.scope).toString(),
			period: store.window,
			layout: dashboardLayout.snapshot()
		})
	);
	let menu = $state<ReturnType<typeof SavedViewsMenu>>();
	export function save() {
		menu?.save();
	}
</script>

{#key key}<SavedViewsMenu
		bind:this={menu}
		storageKey={key}
		{currentQuery}
		onApply={(query) => applyView(query, onScope)}
		placeholder="Weekly review"
		description="Save the current filters, period and widget layout for this project in this browser."
	/>{/key}
