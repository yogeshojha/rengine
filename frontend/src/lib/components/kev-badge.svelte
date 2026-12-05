<script lang="ts">
	import Flame from '@lucide/svelte/icons/flame';
	import { Badge } from '$lib/components/ui/badge';
	import { cn } from '$lib/utils.js';

	let { class: className }: { class?: string } = $props();
</script>

<Badge variant="destructive" class={cn('gap-1 px-1.5 text-2xs font-normal', className)}>
	<Flame class="size-2.5" /> KEV
</Badge>
