<script lang="ts">
	import CircleArrowUp from '@lucide/svelte/icons/circle-arrow-up';
	import * as Sidebar from '$lib/components/ui/sidebar/index.js';
	import { availableLabel, updateLabel } from '$lib/config/updates';
	import { updates } from '$lib/stores/updates.svelte';
	import { cn } from '$lib/utils';

	const update = $derived(updates.available);
</script>

{#if update}
	<Sidebar.Menu>
		<Sidebar.MenuItem>
			<Sidebar.MenuButton
				class="h-7"
				tooltipContent={update.security
					? `${updateLabel(true)} ${update.latest}`
					: availableLabel(update.latest)}
				onclick={() => updates.show()}
			>
				<CircleArrowUp class={cn('size-4', update.security ? 'text-warning' : 'text-info')} />
				<span>{updateLabel(update.security)}</span>
			</Sidebar.MenuButton>
			<Sidebar.MenuBadge
				class={cn(
					'top-1 rounded-full px-1.5 font-mono text-2xs font-semibold',
					update.security
						? 'bg-warning/10 text-warning peer-hover/menu-button:text-warning'
						: 'bg-info/10 text-info peer-hover/menu-button:text-info'
				)}
			>
				{update.latest}
			</Sidebar.MenuBadge>
		</Sidebar.MenuItem>
	</Sidebar.Menu>
{/if}
