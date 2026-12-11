<script lang="ts">
	import Radar from '@lucide/svelte/icons/radar';
	import { Button } from '$lib/components/ui/button';
	import EmptyState from '$lib/components/empty-state.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import { Feature } from '$lib/config/features';
	import type { IconComponent } from '$lib/config/icons';

	interface Props {
		icon: IconComponent;
		targetIds?: string[];
		onLaunched?: () => void;
	}

	let { icon, targetIds = [], onLaunched }: Props = $props();

	let open = $state(false);
</script>

<EmptyState {icon} title="Not scanned">
	<GrantedControl feature={Feature.SCANS}>
		{#snippet children({ denied, props })}
			<Button {...props} size="sm" disabled={denied} onclick={() => (open = true)}>
				<Radar class="size-3.5" />
				Start scan
			</Button>
		{/snippet}
	</GrantedControl>
</EmptyState>

<LaunchDialog
	bind:open
	{targetIds}
	onClose={() => {
		open = false;
		onLaunched?.();
	}}
/>
