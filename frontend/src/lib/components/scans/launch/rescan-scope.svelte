<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import X from '@lucide/svelte/icons/x';
	import Search from '@lucide/svelte/icons/search';
	import { Label } from '$lib/components/ui/label';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import type { RunPreview } from '$lib/types/recheck';
	import { cappedLabel } from '$lib/utilities/rechecks';

	interface Props {
		assets: string[];
		queryLabel?: string;
		preview: RunPreview | null;
		refusal?: string | null;
		loading?: boolean;
		disabled?: boolean;
		onRemove?: (asset: string) => void;
	}

	let {
		assets,
		queryLabel,
		preview,
		refusal = null,
		loading = false,
		disabled = false,
		onRemove
	}: Props = $props();

	const CHIP_SCROLL_AT = 12;
	const TARGET_SCROLL_AT = 8;

	let noun = $derived(
		preview ? (preview.asset_count === 1 ? preview.noun : preview.noun_plural) : 'assets'
	);
	let byQuery = $derived(Boolean(queryLabel));
</script>

{#snippet chips()}
	<div class="flex flex-wrap gap-1.5 p-2">
		{#each assets as asset (asset)}
			<span
				class="inline-flex items-center gap-1.5 rounded-md border bg-background py-0.5 pr-1 pl-2 font-mono text-xs"
			>
				{asset}
				{#if onRemove}
					<button
						type="button"
						class="hit-24 rounded-sm px-0.5 text-muted-foreground hover:text-foreground"
						aria-label="Remove {asset}"
						{disabled}
						onclick={() => onRemove(asset)}
					>
						<X class="size-3" />
					</button>
				{/if}
			</span>
		{/each}
	</div>
{/snippet}

{#snippet targetChips()}
	<div class="flex flex-wrap gap-1">
		{#each preview?.targets ?? [] as t (t.scan_id)}
			<span
				class="inline-flex items-center gap-1.5 rounded border bg-background px-1.5 py-0.5 text-xs"
			>
				<span class="font-mono">{t.target_value}</span>
				<span class="text-muted-foreground tabular-nums">{formatCount(t.count)}</span>
			</span>
		{/each}
	</div>
{/snippet}

<div class="flex flex-col gap-2">
	<Label>
		Assets
		<span class="ml-1 font-normal text-muted-foreground">
			{byQuery ? 'matched by search' : 'selected'}
		</span>
	</Label>

	{#if byQuery}
		<div class="rounded-md border bg-muted/20 p-2">
			<div class="flex items-center gap-2 font-mono text-xs">
				<Search class="size-3.5 shrink-0 text-muted-foreground" />
				<span class="min-w-0 wrap-anywhere">{queryLabel}</span>
			</div>
		</div>
	{:else if assets.length > CHIP_SCROLL_AT}
		<ScrollArea class="h-[104px] rounded-md border bg-muted/20">
			{@render chips()}
		</ScrollArea>
	{:else}
		<div class="rounded-md border bg-muted/20">{@render chips()}</div>
	{/if}

	{#if loading && !preview}
		<Skeleton class="h-4 w-52" />
	{:else if refusal}
		<p class="text-xs text-destructive">{refusal}</p>
	{:else if preview}
		<div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
			<span class="font-medium text-foreground tabular-nums">
				{formatCount(preview.asset_count)}
				{noun}
			</span>
			{#if preview.target_count > 1}
				<span>·</span>
				<span>{preview.target_count} targets</span>
			{/if}
			{#if preview.capped}
				<span>·</span>
				<span class="text-warning">{cappedLabel(preview)}</span>
			{/if}
		</div>
		{#if preview.targets.length > 1}
			{#if preview.targets.length > TARGET_SCROLL_AT}
				<ScrollArea class="h-[68px]">{@render targetChips()}</ScrollArea>
			{:else}
				{@render targetChips()}
			{/if}
		{/if}
	{/if}
</div>
