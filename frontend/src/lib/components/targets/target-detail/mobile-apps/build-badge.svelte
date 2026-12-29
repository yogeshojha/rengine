<script lang="ts">
	import { Badge } from '$lib/components/ui/badge';
	import { BUILD, type Build } from '$lib/config/mobile-apps';

	interface Props {
		build: Build;
	}

	let { build }: Props = $props();

	let spec = $derived(BUILD[build]);
</script>

<Badge variant={spec.variant} class="h-5 gap-1 px-1.5 text-2xs font-normal">
	<spec.icon strokeWidth={1.75} aria-hidden="true" />
	{spec.label}
</Badge>
