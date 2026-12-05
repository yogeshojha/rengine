<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { toast } from 'svelte-sonner';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import Copy from '@lucide/svelte/icons/copy';
	import Asterisk from '@lucide/svelte/icons/asterisk';
	import CircleSlash from '@lucide/svelte/icons/circle-slash';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Button } from '$lib/components/ui/button';
	import Hint from '$lib/components/hint.svelte';
	import TechIcon from '$lib/components/scans/results/tech-icon.svelte';
	import OverflowPopover from '$lib/components/scans/results/table/overflow-popover.svelte';
	import HighlightText from '$lib/components/scans/results/table/highlight-text.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import { ASSET_LEAD_COLUMNS } from './columns';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { formatShortDate, relativeTime } from '$lib/utilities/dates';
	import { openExternal } from '$lib/utilities/links';
	import {
		httpStatusReason,
		httpStatusTextClass,
		isPrivateIp
	} from '$lib/utilities/scan-correlation';
	import { stopProp } from '$lib/utilities';
	import type { TargetAssetRow } from '$lib/types/target-asset';

	interface Props {
		asset: TargetAssetRow;
		columns: TableColumn[];
		term: string;
	}

	let { asset, columns, term }: Props = $props();

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const MAX_TECH = 3;

	let shown = $derived(new Set(columns.map((c) => c.key)));
	let scanHref = $derived(
		ROUTES.scanTab(asset.last_scan_id, WEB.tab, { [WEB.queryParam]: `host:${asset.name}` })
	);
	const width = (key: string) => columns.find((c) => c.key === key)?.width ?? '';
	const grow = (key: string) => {
		const col = columns.find((c) => c.key === key);
		if (!col?.grow) return 'shrink-0';
		return /(^|\s)min-w-/.test(col.width)
			? 'flex-1 contain-inline-size'
			: 'min-w-0 flex-1 contain-inline-size';
	};
	const [HOST_COL, STATUS_COL] = ASSET_LEAD_COLUMNS;

	async function copyHost() {
		if (await writeClipboard(asset.name)) toast.success('Web asset copied');
	}
</script>

<div
	role="row"
	class="group flex items-center gap-3 px-4 py-2.5 transition-colors {rowTone(false, false)}"
>
	<div role="cell" class="flex flex-col gap-0.5 {HOST_COL.width}">
		<div class="flex min-w-0 items-center gap-1.5">
			<Hint text={asset.name}>
				{#snippet child(props)}
					<a
						{...props}
						href={scanHref}
						class="truncate font-mono text-sm {asset.current
							? ''
							: 'text-muted-foreground line-through decoration-muted-foreground/40'} hover:text-primary"
					>
						<HighlightText text={asset.name} terms={[term]} />
					</a>
				{/snippet}
			</Hint>
			{#if asset.is_new}
				<Hint text="First seen in the latest scan">
					{#snippet child(props)}
						<span
							{...props}
							class="flex h-5 shrink-0 items-center text-2xs font-medium text-info uppercase"
						>
							New
						</span>
					{/snippet}
				</Hint>
			{/if}
			{#if !asset.current}
				<Hint text="Not found by the latest scan">
					{#snippet child(props)}
						<span {...props} class="flex h-5 shrink-0 items-center text-muted-foreground">
							<CircleSlash class="size-3.5" />
						</span>
					{/snippet}
				</Hint>
			{/if}
			{#if asset.is_wildcard}
				<Hint text="Wildcard record">
					{#snippet child(props)}
						<span {...props} class="flex h-5 shrink-0 items-center text-warning">
							<Asterisk class="size-3.5" />
						</span>
					{/snippet}
				</Hint>
			{/if}
		</div>
		{#if asset.cname}
			<Hint text={asset.cname}>
				{#snippet child(props)}
					<span {...props} class="truncate font-mono text-xs text-muted-foreground"
						>→ {asset.cname}</span
					>
				{/snippet}
			</Hint>
		{/if}
	</div>

	<div role="cell" class={STATUS_COL.width}>
		{#if asset.status_code == null}
			<span class="text-xs text-muted-foreground">—</span>
		{:else}
			<Hint text={httpStatusReason(asset.status_code)}>
				{#snippet child(props)}
					<span
						{...props}
						class="font-mono text-sm tabular-nums {httpStatusTextClass(asset.status_code)}"
					>
						{asset.status_code}
					</span>
				{/snippet}
			</Hint>
		{/if}
	</div>

	{#if shown.has('title')}
		<Hint text={asset.title || undefined}>
			{#snippet child(props)}
				<div
					{...props}
					role="cell"
					class="hidden {grow('title')} {width(
						'title'
					)} truncate text-sm text-muted-foreground sm:block"
				>
					{#if asset.title}
						<HighlightText text={asset.title} terms={[term]} />
					{:else}
						—
					{/if}
				</div>
			{/snippet}
		</Hint>
	{/if}

	{#if shown.has('tech')}
		<div role="cell" class="hidden {width('tech')} shrink-0 sm:flex sm:items-center sm:gap-1">
			{#each asset.tech.slice(0, MAX_TECH) as name (name)}
				<Hint text={name}>
					{#snippet child(props)}
						<span {...props} class="flex h-5 shrink-0 items-center">
							<TechIcon {name} class="size-4" />
						</span>
					{/snippet}
				</Hint>
			{/each}
			{#if asset.tech.length > MAX_TECH}
				<OverflowPopover items={asset.tech} shown={MAX_TECH} label="technologies" icons />
			{:else if asset.tech.length === 0 && asset.webserver}
				<span class="truncate text-xs text-muted-foreground">{asset.webserver}</span>
			{:else if asset.tech.length === 0}
				<span class="text-xs text-muted-foreground">—</span>
			{/if}
		</div>
	{/if}

	{#if shown.has('ip')}
		<div role="cell" class="hidden {width('ip')} shrink-0 flex-col sm:flex">
			{#if asset.ip}
				<span class="truncate font-mono text-xs">
					<HighlightText text={asset.ip} terms={[term]} />
				</span>
				{#if asset.is_cdn}
					<span class="truncate text-xs text-muted-foreground">{asset.cdn_name || 'CDN'}</span>
				{:else if asset.asn_org}
					<span class="truncate text-xs text-muted-foreground">{asset.asn_org}</span>
				{:else if isPrivateIp(asset.ip)}
					<span class="truncate text-xs text-muted-foreground">Private range</span>
				{/if}
			{:else if asset.resolved_ips.length}
				<span class="truncate font-mono text-xs">{asset.resolved_ips[0]}</span>
			{:else}
				<span class="text-xs text-muted-foreground">Does not resolve</span>
			{/if}
		</div>
	{/if}

	{#if shown.has('scans')}
		<div
			role="cell"
			class="hidden {width('scans')} shrink-0 justify-end text-sm tabular-nums sm:flex"
		>
			{formatCount(asset.scan_count)}
		</div>
	{/if}

	{#if shown.has('first_seen')}
		<div
			role="cell"
			class="hidden {width(
				'first_seen'
			)} shrink-0 justify-end text-xs text-muted-foreground sm:flex"
		>
			<Hint text={formatShortDate(asset.first_seen)}>
				{#snippet child(props)}
					<span {...props}>{relativeTime(asset.first_seen)}</span>
				{/snippet}
			</Hint>
		</div>
	{/if}

	{#if shown.has('last_seen')}
		<div
			role="cell"
			class="hidden {width('last_seen')} shrink-0 justify-end text-xs text-muted-foreground sm:flex"
		>
			<Hint text={formatShortDate(asset.last_seen)}>
				{#snippet child(props)}
					<span {...props}>{relativeTime(asset.last_seen)}</span>
				{/snippet}
			</Hint>
		</div>
	{/if}

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{ACTIONS_PIN} {pinTone(false, false)}" onclick={stopProp}>
		<div class={ACTIONS_BODY}>
			<DropdownMenu.Root>
				<DropdownMenu.Trigger>
					{#snippet child({ props })}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="size-7"
							aria-label="Actions for {asset.name}"
						>
							<Ellipsis class="size-4" />
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end" class="w-56">
					<DropdownMenu.Item>
						{#snippet child({ props })}
							<a {...props} href={scanHref}>
								<ExternalLink class="size-4" /> Open in scan
							</a>
						{/snippet}
					</DropdownMenu.Item>
					<DropdownMenu.Item onclick={copyHost}>
						<Copy class="size-4" /> Copy web asset
					</DropdownMenu.Item>
					{#if asset.url}
						{@const url = asset.url}
						<DropdownMenu.Separator />
						<DropdownMenu.Item onclick={() => openExternal(url)}>
							<ExternalLink class="size-4" /> Open in browser
						</DropdownMenu.Item>
					{/if}
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		</div>
	</div>
</div>
