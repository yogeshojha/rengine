<script lang="ts">
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import { SECRET_WIDTHS, type SecretSortKey } from './columns';

	interface Props {
		projectWide?: boolean;
		sortKey: string;
		sortDir: 1 | -1;
		selectAllChecked?: boolean | 'indeterminate';
		onSelectAll?: () => void;
		onSort: (key: SecretSortKey) => void;
		sticky?: boolean;
		top?: number;
	}

	let {
		projectWide = false,
		sortKey,
		sortDir,
		selectAllChecked,
		onSelectAll,
		onSort,
		sticky = false,
		top = 0
	}: Props = $props();
</script>

{#snippet sortable(key: SecretSortKey, label: string, klass: string)}
	<div
		role="columnheader"
		aria-sort={sortKey !== key ? 'none' : sortDir === 1 ? 'ascending' : 'descending'}
		class={klass}
	>
		<button
			type="button"
			class="relative flex items-center gap-1 rounded-sm uppercase outline-none after:absolute after:-inset-x-1 after:-inset-y-2 hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/70 {sortKey ===
			key
				? 'text-foreground'
				: ''}"
			onclick={() => onSort(key)}
		>
			{label}
			{#if sortKey === key}
				{#if sortDir === 1}<ArrowUp class="size-3" />{:else}<ArrowDown class="size-3" />{/if}
			{/if}
		</button>
	</div>
{/snippet}

<div
	role="rowgroup"
	class={sticky ? 'z-10 bg-card md:sticky' : ''}
	style={sticky ? `top: calc(var(--scan-tabs-h, 0px) + ${top}px)` : undefined}
>
	<div
		role="row"
		class="flex items-center gap-3 border-b bg-muted/20 px-4 py-2 text-2xs font-medium tracking-wide text-muted-foreground uppercase"
	>
		{#if onSelectAll}
			<div role="columnheader" class="hidden shrink-0 sm:flex">
				<Checkbox
					checked={selectAllChecked === true}
					indeterminate={selectAllChecked === 'indeterminate'}
					onCheckedChange={onSelectAll}
					aria-label="Select every secret on this page"
				/>
			</div>
		{/if}
		<div role="columnheader" class="min-w-0 flex-1">Secret</div>

		{#if projectWide}
			<div role="columnheader" class={SECRET_WIDTHS.target}>Target</div>
		{/if}

		{@render sortable('kind', 'Kind', SECRET_WIDTHS.kind)}
		{@render sortable('state', 'State', SECRET_WIDTHS.state)}
		{@render sortable('hosts', 'Web asset', SECRET_WIDTHS.asset)}
		{@render sortable('seen', 'Seen', SECRET_WIDTHS.seen)}

		<div role="columnheader" class={SECRET_WIDTHS.actions}>
			<span class="sr-only">Actions</span>
		</div>
	</div>
</div>
