<script lang="ts">
	import BuildBadge from '../mobile-apps/build-badge.svelte';
	import Cell from '$lib/components/cell.svelte';
	import PlatformIcon from '$lib/components/icons/platform-icon.svelte';
	import NewBadge from '$lib/components/new-badge.svelte';
	import {
		Build,
		MOBILE_APPS_LABEL,
		MOBILE_APPS_TAB,
		PLATFORM,
		Platform
	} from '$lib/config/mobile-apps';
	import { ROUTES } from '$lib/config/routes';
	import type { MobileAppsReport } from '$lib/types/mobile-apps';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		targetId: string;
		report: MobileAppsReport;
		class?: string;
	}

	let { targetId, report, class: className = '' }: Props = $props();

	const TOP = 4;

	let counts = $derived([
		{ platform: Platform.IOS, value: report.ios },
		{ platform: Platform.ANDROID, value: report.android }
	]);
	let top = $derived(
		[...report.apps]
			.sort(
				(a, b) =>
					Number(b.is_new) - Number(a.is_new) ||
					Number(b.build !== Build.PRODUCTION) - Number(a.build !== Build.PRODUCTION)
			)
			.slice(0, TOP)
	);
</script>

<Cell
	id="mobile-apps"
	title={MOBILE_APPS_LABEL}
	href={ROUTES.target(targetId, MOBILE_APPS_TAB)}
	class={className}
>
	{#snippet tools()}
		{#if report.new > 0}
			<NewBadge count={report.new} />
		{/if}
	{/snippet}
	<div class="grid grid-cols-2 gap-3">
		{#each counts as c (c.platform)}
			<div class="flex flex-col gap-1">
				<span
					class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
				>
					<PlatformIcon platform={c.platform} />
					{PLATFORM[c.platform].label}
				</span>
				<span class="text-lg leading-7 font-semibold tabular-nums">{formatCount(c.value)}</span>
			</div>
		{/each}
	</div>
	<ul class="flex flex-col gap-1 border-t pt-2.5">
		{#each top as app (`${app.platform}|${app.identifier}`)}
			<li class="flex items-center gap-2 text-xs">
				<span class="flex h-5 shrink-0 items-center text-muted-foreground">
					<PlatformIcon platform={app.platform} />
				</span>
				{#if app.name}
					<span class="min-w-0 flex-1 truncate">{app.name}</span>
				{:else}
					<span class="min-w-0 flex-1 truncate font-mono">{app.app_id}</span>
				{/if}
				{#if app.is_new}
					<NewBadge />
				{/if}
				{#if app.build !== Build.PRODUCTION}
					<BuildBadge build={app.build} />
				{/if}
			</li>
		{/each}
	</ul>
	{#snippet footer()}
		<span>
			{formatCount(report.declaring_hosts)} of {formatCount(report.hosts_checked)} hosts
		</span>
		{#if report.not_production > 0}
			<span>{formatCount(report.not_production)} not production</span>
		{/if}
	{/snippet}
</Cell>
