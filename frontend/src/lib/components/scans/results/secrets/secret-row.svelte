<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { REVEAL, rowTone } from '$lib/components/scans/results/table/columns';
	import NewBadge from '$lib/components/new-badge.svelte';
	import { excludeToken } from '$lib/utilities/scan-insights';
	import { quoted } from '$lib/utilities/query-lexer';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import Globe from '@lucide/svelte/icons/globe';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import Hint from '$lib/components/hint.svelte';
	import HighlightText from '../table/highlight-text.svelte';
	import { relativeTime } from '$lib/utilities/dates';
	import { pluralLabel } from '$lib/utilities/strings';
	import { stopProp } from '$lib/utilities';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { STATE_BADGE, STATE_LABELS } from '$lib/config/secrets';
	import type { SecretRead } from '$lib/types/secret';
	import { SECRET_WIDTHS } from './columns';

	interface Props {
		row: SecretRead;
		index: number;
		focused?: boolean;
		term?: string;
		selected: boolean;
		checked?: boolean;
		projectWide?: boolean;
		onCheck?: (id: string) => void;
		onOpen: (row: SecretRead) => void;
		onFilter?: (token: string) => void;
	}

	let {
		row,
		index,
		focused = false,
		term = '',
		selected,
		checked = false,
		projectWide = false,
		onCheck,
		onOpen,
		onFilter
	}: Props = $props();

	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];

	let firstLine = $derived(row.value.split('\n')[0]);
	let assetHref = $derived(
		ROUTES.results(WEB.tab, projectWide ? null : row.scan_id, {
			[WEB.queryParam]: `name=${quoted(row.host)}`
		})
	);
</script>

<div
	class="group flex cursor-pointer items-center gap-3 px-4 py-3 transition-colors {rowTone(
		selected,
		focused
	)}"
	data-secret-row-index={index}
	onclick={() => onOpen(row)}
	onkeydown={(e) => {
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen(row);
		}
	}}
	role="row"
	tabindex="0"
	aria-label="Open {row.kind_label}"
>
	{#if onCheck}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div role="cell" class="hidden shrink-0 sm:flex" onclick={stopProp}>
			<Checkbox
				{checked}
				onCheckedChange={() => onCheck(row.id)}
				aria-label="Select {row.kind_label}"
				class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
			/>
		</div>
	{/if}

	<div role="cell" class="min-w-0 flex-1">
		<div class="flex min-w-0 items-center gap-2">
			<span class="truncate font-mono text-sm">{firstLine}</span>
		</div>
		<div class="mt-0.5 flex min-w-0 items-start gap-1.5 text-xs text-muted-foreground">
			{#if row.is_new}
				<NewBadge />
			{/if}
			<span class="truncate @3xl/secrets:hidden">{row.kind_label}</span>
			<span class="hidden min-w-0 wrap-anywhere @3xl/secrets:inline"
				><HighlightText text={row.url} {term} /></span
			>
			<span class="text-muted-foreground sm:hidden">·</span>
			<span class="shrink-0 tabular-nums sm:hidden">{relativeTime(row.discovered_at)}</span>
		</div>
	</div>

	{#if projectWide}
		<div role="cell" class={SECRET_WIDTHS.target}>
			<Hint text={row.target_value ?? ''}>
				{#snippet child(props)}
					<span {...props} class="truncate font-mono text-sm">{row.target_value}</span>
				{/snippet}
			</Hint>
		</div>
	{/if}

	<div role="cell" class={SECRET_WIDTHS.kind}>
		<span class="truncate text-sm">{row.kind_label}</span>
	</div>

	<div role="cell" class={SECRET_WIDTHS.state}>
		<Badge variant={STATE_BADGE[row.state] ?? 'outline'}>
			{STATE_LABELS[row.state] ?? row.state}
		</Badge>
	</div>

	<div role="cell" class={SECRET_WIDTHS.asset}>
		<div class="min-w-0">
			<div class="flex min-w-0 items-start gap-1.5 text-sm">
				<span class="flex h-5 shrink-0 items-center">
					<Globe class="size-3.5 text-muted-foreground" />
				</span>
				<span class="min-w-0 font-mono wrap-anywhere"><HighlightText text={row.host} {term} /></span
				>
			</div>
			<div class="mt-0.5 truncate pl-5 text-xs text-muted-foreground">
				{#if row.hosts > 1}
					{formatCount(row.hosts)} web assets
				{:else}
					{row.source_label}
				{/if}
			</div>
		</div>
	</div>

	<div
		role="cell"
		class="{SECRET_WIDTHS.seen} items-center text-right text-xs text-muted-foreground tabular-nums"
	>
		{relativeTime(row.discovered_at)}
	</div>

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{SECRET_WIDTHS.actions} items-center" onclick={stopProp}>
		{#if onFilter}
			<Hint text="Hide all sightings of this value">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon"
						class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
						aria-label="Hide all sightings of this value"
						onclick={(e) => {
							e.stopPropagation();
							onFilter?.(excludeToken('fingerprint', row.fingerprint));
						}}
					>
						<EyeOff class="h-4 w-4" />
					</Button>
				{/snippet}
			</Hint>
		{/if}
		<DropdownMenu.Root>
			<DropdownMenu.Trigger>
				{#snippet child({ props })}
					<Button
						{...props}
						variant="ghost"
						size="icon"
						class="size-7"
						aria-label="Actions for {row.kind_label}"
					>
						<Ellipsis class="h-4 w-4" />
					</Button>
				{/snippet}
			</DropdownMenu.Trigger>
			<DropdownMenu.Content align="end" class="w-44">
				<DropdownMenu.Item onclick={() => onOpen(row)} class="gap-2">
					<ExternalLink class="h-4 w-4" /> Open
				</DropdownMenu.Item>
				{#if onFilter}
					<DropdownMenu.Separator />
					<DropdownMenu.Item
						onclick={() => onFilter?.(excludeToken('fingerprint', row.fingerprint))}
						class="gap-2"
					>
						<EyeOff class="h-4 w-4" />
						<span class="truncate">Hide all sightings of this value</span>
					</DropdownMenu.Item>
					<DropdownMenu.Item
						onclick={() => onFilter?.(excludeToken('secret', row.kind))}
						class="gap-2"
					>
						<EyeOff class="h-4 w-4" /> Hide all {pluralLabel(row.kind_label)}
					</DropdownMenu.Item>
				{/if}
				<DropdownMenu.Separator />
				<DropdownMenu.Item class="gap-2">
					{#snippet child({ props })}
						<a {...props} href={assetHref}>
							<Globe class="h-4 w-4" /> Open web asset
						</a>
					{/snippet}
				</DropdownMenu.Item>
			</DropdownMenu.Content>
		</DropdownMenu.Root>
	</div>
</div>
