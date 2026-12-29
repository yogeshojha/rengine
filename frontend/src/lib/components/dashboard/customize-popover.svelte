<script lang="ts">
	import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal';
	import { Button } from '$lib/components/ui/button';
	import * as Popover from '$lib/components/ui/popover';
	import { Switch } from '$lib/components/ui/switch';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import { OVERVIEW_WIDGETS, widgetSpec } from '$lib/config/dashboard-widgets';
	import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';

	let open = $state(false);
	let confirming = $state(false);
	export function show() {
		open = true;
	}
	export function reset() {
		confirming = true;
	}
	const widgets = OVERVIEW_WIDGETS.map((id) => widgetSpec(id)!);
</script>

<Popover.Root bind:open>
	<Popover.Trigger>
		{#snippet child({ props })}
			<button {...props} aria-label="Customize" class="customizeTrigger">
				<SlidersHorizontal class="size-4" />
				Customize
			</button>
		{/snippet}
	</Popover.Trigger>
	<Popover.Content align="end" class="w-80 p-0">
		<ScrollArea class="max-h-[70vh] [&>[data-slot=scroll-area-viewport]]:max-h-[70vh]">
			<div class="flex flex-col gap-1 px-3 py-2">
				{#each widgets.filter((w) => dashboardLayout.available(w)) as w (w.id)}
					<label class="flex cursor-pointer items-center justify-between gap-3 py-1 text-sm">
						<span class="min-w-0 truncate">{w.label}</span>
						<Switch
							checked={dashboardLayout.visible(w.id)}
							onCheckedChange={(v) => (v ? dashboardLayout.show(w.id) : dashboardLayout.hide(w.id))}
							aria-label={w.label}
						/>
					</label>
				{/each}
			</div>
		</ScrollArea>
		<div class="flex items-center justify-end border-t px-3 py-2 text-xs text-muted-foreground">
			<Button
				variant="ghost"
				size="sm"
				class="h-7 px-2 text-xs"
				disabled={!dashboardLayout.customized}
				onclick={() => {
					open = false;
					confirming = true;
				}}
			>
				Reset
			</Button>
		</div>
	</Popover.Content>
</Popover.Root>

<ConfirmDialog
	open={confirming}
	title="Reset layout"
	description="Widget visibility returns to the default."
	confirmLabel="Reset"
	destructive
	onOpenChange={(next) => (confirming = next)}
	onConfirm={() => {
		dashboardLayout.reset();
		confirming = false;
	}}
/>
