<script lang="ts">
	import { OVERVIEW_ROWS } from '$lib/config/dashboard-widgets';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { dashboardLayout } from '$lib/stores/dashboard-layout.svelte';

	const show = (id: string) => dashboardLayout.visible(id);
</script>

<div class="asm" aria-busy="true" aria-label="Loading dashboard">
	<div class="title between wrap">
		<div class="grid gap-2"><Skeleton class="h-8 w-44" /><Skeleton class="h-4 w-52" /></div>
		<Skeleton class="h-9 w-72" />
	</div>
	{#if show('briefing')}
		<div class="card mb-4">
			<div class="cap between"><Skeleton class="h-5 w-36" /><Skeleton class="h-5 w-24" /></div>
			<div class="grid gap-4 border-t p-5">
				<Skeleton class="h-5 w-2/3" /><Skeleton class="h-5 w-5/6" /><Skeleton class="h-5 w-1/2" />
			</div>
		</div>
	{/if}
	{#if show('metrics')}
		<div class="metrics">
			{#each [0, 1, 2, 3] as key (key)}
				<div class="card metric">
					<Skeleton class="h-4 w-24" /><Skeleton class="my-3 h-8 w-16" /><Skeleton
						class="h-4 w-28"
					/>
				</div>
			{/each}
		</div>
	{/if}
	<div class="overviewGrid">
		{#each OVERVIEW_ROWS as pair (pair[0])}
			{#if pair.some(show)}
				<div class="pair" class:single={pair.length === 1 || !pair.every(show)}>
					{#each pair.filter(show) as id (id)}
						<div class="card">
							<div class="cap between">
								<Skeleton class="h-5 w-36" /><Skeleton class="size-8" />
							</div>
							{#if id === 'geo' || id === 'distribution'}
								<Skeleton class="mx-auto my-6 size-48 rounded-full" />
							{:else}
								{#each [1, 2, 3, 4, 5] as row (row)}
									<div class="between border-t p-5">
										<Skeleton class="h-5 w-16" /><Skeleton class="h-5 w-1/2" /><Skeleton
											class="h-5 w-1/6"
										/>
									</div>
								{/each}
							{/if}
							<div class="foot"><Skeleton class="h-4 w-24" /></div>
						</div>
					{/each}
				</div>
			{/if}
		{/each}
	</div>
</div>
