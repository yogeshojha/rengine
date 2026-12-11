<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import * as Tooltip from '$lib/components/ui/tooltip';
	import { percentLabel } from '$lib/utilities/strings';

	export interface Segment {
		key: string;
		label: string;
		count: number;
		color: string;
		filter?: string;
	}

	interface Props {
		segments: Segment[];
		total: number;
		label: string;
		onSelect?: (filter: string) => void;
		inline?: boolean;
	}

	let { segments, total, label, onSelect, inline = false }: Props = $props();

	const MIN_BAR_SEGMENTS = 2;

	const pct = (n: number) => (total > 0 ? (n / total) * 100 : 0);
	const pctLabel = (n: number) => percentLabel(pct(n));
</script>

<div class="flex flex-col gap-3">
	{#if segments.length >= MIN_BAR_SEGMENTS}
		<div class="flex h-1.5 w-full gap-0.5" role="img" aria-label={label}>
			{#each segments as s (s.key)}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							{#if s.filter && onSelect}
								<button
									{...props}
									type="button"
									class="relative h-full min-w-1.5 cursor-pointer rounded-full transition-opacity before:absolute before:inset-x-0 before:-inset-y-[9px] before:content-[''] hover:opacity-75"
									style="flex:{s.count} 1 0;background:{s.color}"
									aria-label="{s.label}, {s.count}"
									onclick={() => onSelect(s.filter!)}
								></button>
							{:else}
								<span
									{...props}
									class="h-full min-w-1.5 rounded-full"
									style="flex:{s.count} 1 0;background:{s.color}"
								></span>
							{/if}
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content side="top" class="tabular-nums">
						{s.label} · {formatCount(s.count)} · {pctLabel(s.count)}
					</Tooltip.Content>
				</Tooltip.Root>
			{/each}
		</div>
	{/if}

	<ul class="-mx-1.5 flex {inline ? 'flex-wrap items-center gap-x-2' : 'flex-col'}">
		{#each segments as s (s.key)}
			<li>
				{#if s.filter && onSelect}
					<button
						type="button"
						class="flex {inline
							? ''
							: 'w-full'} cursor-pointer items-center gap-2.5 rounded-md px-1.5 py-1 text-left transition-colors hover:bg-muted/50"
						onclick={() => onSelect(s.filter!)}
					>
						{@render row(s)}
					</button>
				{:else}
					<div class="flex {inline ? '' : 'w-full'} items-center gap-2.5 px-1.5 py-1">
						{@render row(s)}
					</div>
				{/if}
			</li>
		{/each}
	</ul>
</div>

{#snippet row(s: Segment)}
	<span class="size-2 shrink-0 rounded-[2px]" style="background:{s.color}" aria-hidden="true"
	></span>
	<span class="min-w-0 {inline ? '' : 'flex-1'} truncate text-sm leading-5">{s.label}</span>
	<span class="text-sm font-medium tabular-nums">{formatCount(s.count)}</span>
	<span
		class="{inline ? '' : 'w-9'} shrink-0 text-right text-xs text-muted-foreground tabular-nums"
	>
		{pctLabel(s.count)}
	</span>
{/snippet}
