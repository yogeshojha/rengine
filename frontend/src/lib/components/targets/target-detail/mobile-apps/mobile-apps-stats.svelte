<script lang="ts">
	import FlaskConical from '@lucide/svelte/icons/flask-conical';
	import Globe from '@lucide/svelte/icons/globe';
	import Smartphone from '@lucide/svelte/icons/smartphone';
	import PlatformIcon from '$lib/components/icons/platform-icon.svelte';
	import { PLATFORM, Platform } from '$lib/config/mobile-apps';
	import type { MobileAppsReport } from '$lib/types/mobile-apps';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		report: MobileAppsReport;
	}

	let { report }: Props = $props();

	const LABEL = 'flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase';
	const CELL = '-mr-px -mb-px flex min-w-0 flex-col gap-1.5 border-r border-b px-4 py-3.5';
	const VALUE = 'text-lg leading-7 font-semibold tabular-nums';

	let platforms = $derived([
		{ platform: Platform.IOS, value: report.ios },
		{ platform: Platform.ANDROID, value: report.android }
	]);
</script>

<div
	class="grid grid-cols-2 overflow-hidden rounded-xl border bg-card sm:grid-cols-3 xl:grid-cols-5"
>
	<div class={CELL}>
		<span class={LABEL}>
			<Smartphone class="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
			<span class="truncate">Apps</span>
		</span>
		<span class={VALUE}>{formatCount(report.total)}</span>
	</div>
	{#each platforms as p (p.platform)}
		<div class={CELL}>
			<span class={LABEL}>
				<PlatformIcon platform={p.platform} />
				<span class="truncate">{PLATFORM[p.platform].label}</span>
			</span>
			<span class={VALUE}>{formatCount(p.value)}</span>
		</div>
	{/each}
	<div class={CELL}>
		<span class={LABEL}>
			<FlaskConical class="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
			<span class="truncate">Not production</span>
		</span>
		<span class="{VALUE} {report.not_production ? 'text-warning' : ''}">
			{formatCount(report.not_production)}
		</span>
	</div>
	<div class={CELL}>
		<span class={LABEL}>
			<Globe class="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
			<span class="truncate">Declaring hosts</span>
		</span>
		<span class={VALUE}>
			{formatCount(report.declaring_hosts)}
			<span class="text-xs font-normal text-muted-foreground">
				of {formatCount(report.hosts_checked)}
			</span>
		</span>
	</div>
</div>
