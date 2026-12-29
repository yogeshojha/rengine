<script lang="ts">
	import Smartphone from '@lucide/svelte/icons/smartphone';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { ROUTES } from '$lib/config/routes';
	import { MOBILE_APPS_LABEL, MOBILE_APPS_TAB } from '$lib/config/mobile-apps';
	import type { MobileAppsBetween } from '$lib/types/compare';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		targetId: string;
		apps: MobileAppsBetween;
	}

	let { targetId, apps }: Props = $props();
</script>

<a
	href={ROUTES.target(targetId, MOBILE_APPS_TAB)}
	class="flex flex-wrap items-center gap-x-2.5 gap-y-1 border-b px-6 py-2.5 text-sm hover:bg-accent/30"
>
	<Smartphone class="size-3.5 text-muted-foreground" />
	<span>{MOBILE_APPS_LABEL}</span>
	<span class="text-muted-foreground tabular-nums">
		{formatCount(apps.added)} added · {formatCount(apps.removed)} removed
	</span>
	<ArrowRight class="ml-auto size-3.5 text-muted-foreground" />
</a>
