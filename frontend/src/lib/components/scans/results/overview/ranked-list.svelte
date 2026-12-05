<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import type { Snippet } from 'svelte';
	import { Badge } from '$lib/components/ui/badge';
	import Hint from '$lib/components/hint.svelte';
	import { percentLabel } from '$lib/utilities/strings';

	interface RankedSegment {
		key: string;
		count: number;
		color: string;
	}

	export interface RankedRow {
		key: string;
		label: string;
		count: number;
		sub?: string;
		mono?: boolean;
		badge?: string;
		meta?: string;
		filter?: string;
		hint?: string;
		segments?: RankedSegment[];
	}

	interface Props {
		rows: RankedRow[];
		base: number;
		onSelect?: (filter: string) => void;
		icon?: Snippet<[RankedRow]>;
	}

	let { rows, base, onSelect, icon }: Props = $props();

	const MIN_METER = 1.5;

	const share = (n: number) => (base > 0 ? (n / base) * 100 : 0);
	const shareLabel = (n: number) => percentLabel(share(n));

	let list = $state<HTMLElement | null>(null);
	let clipped = $state<Record<string, boolean>>({});

	$effect(() => {
		void rows;
		const el = list;
		if (!el) return;
		const measure = () => {
			const next: Record<string, boolean> = {};
			for (const node of el.querySelectorAll<HTMLElement>('[data-ranked-label]')) {
				next[node.dataset.rankedLabel ?? ''] = node.scrollWidth > node.clientWidth + 1;
			}
			clipped = next;
		};
		measure();
		const observer = new ResizeObserver(measure);
		observer.observe(el);
		return () => observer.disconnect();
	});
</script>

<ul bind:this={list} class="-mx-2 flex flex-col gap-0.5">
	{#each rows as r (r.key)}
		{@const clickable = !!r.filter && !!onSelect}
		<li>
			<button
				type="button"
				class="group flex w-full flex-col gap-1.5 rounded-md px-2 py-1.5 text-left transition-colors {clickable
					? 'cursor-pointer hover:bg-muted/50'
					: 'cursor-default'}"
				disabled={!clickable}
				onclick={() => r.filter && onSelect?.(r.filter)}
			>
				<span class="flex w-full items-center gap-2">
					{#if icon}
						<span class="flex h-5 w-4 shrink-0 items-center justify-center">
							{@render icon(r)}
						</span>
					{/if}
					<span class="flex min-w-0 flex-1 flex-col">
						<Hint text={r.hint ?? (clipped[r.key] ? r.label : null)}>
							{#snippet child(props)}
								<span
									{...props}
									data-ranked-label={r.key}
									class="truncate leading-5 {r.mono ? 'font-mono text-xs' : 'text-sm'}"
								>
									{r.label}
									{#if r.meta}<span class="ml-1.5 text-2xs text-muted-foreground tabular-nums"
											>{r.meta}</span
										>{/if}
								</span>
							{/snippet}
						</Hint>
						{#if r.sub}
							<span class="truncate text-xs leading-4 text-muted-foreground">{r.sub}</span>
						{/if}
					</span>
					{#if r.badge}
						<span class="flex h-5 shrink-0 items-center">
							<Badge variant="warning" class="h-4 px-1 text-2xs">{r.badge}</Badge>
						</span>
					{/if}
					<span class="text-sm font-medium tabular-nums">{formatCount(r.count)}</span>
					<span class="w-9 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
						{shareLabel(r.count)}
					</span>
				</span>
				<span class="block h-1 w-full overflow-hidden rounded-full bg-muted" aria-hidden="true">
					<span
						class="flex h-full overflow-hidden rounded-full"
						style="width:{Math.max(MIN_METER, share(r.count))}%"
					>
						{#if r.segments?.length}
							{#each r.segments as s (s.key)}
								<span class="h-full" style="flex:{s.count} 1 0;background:{s.color}"></span>
							{/each}
						{:else}
							<span class="h-full flex-1 bg-series"></span>
						{/if}
					</span>
				</span>
			</button>
		</li>
	{/each}
</ul>
