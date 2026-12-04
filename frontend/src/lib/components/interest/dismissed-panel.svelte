<script lang="ts">
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { toast } from 'svelte-sonner';
	import * as Card from '$lib/components/ui/card';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import EmptyState from '$lib/components/empty-state.svelte';
	import PanelHead from '$lib/components/panel-head.svelte';
	import { interestApi } from '$lib/api/interest';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { interestCatalog } from '$lib/stores/interest-catalog.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { relativeTime } from '$lib/utilities/dates';
	import type { InterestDismissal } from '$lib/types/interest';

	let rows = $state<InterestDismissal[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	const restoring = new SvelteSet<string>();

	let projectId = $derived(projectsStore.activeProject?.id ?? '');

	$effect(() => {
		untrack(() => interestCatalog.load());
	});

	$effect(() => {
		const id = projectId;
		if (!id) return;
		void load(id);
	});

	async function load(id: string): Promise<void> {
		loading = true;
		try {
			rows = await interestApi.dismissals(id);
			error = null;
		} catch (e) {
			error = e instanceof Error ? e.message : 'Dismissals not loaded';
		} finally {
			loading = false;
		}
	}

	async function restore(row: InterestDismissal): Promise<void> {
		restoring.add(row.id);
		try {
			await interestApi.restore(projectId, row.id);
			rows = rows.filter((r) => r.id !== row.id);
			toast.success(`${row.host} restored`);
		} catch {
			toast.error('Dismissal not restored');
		} finally {
			restoring.delete(row.id);
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<PanelHead title="Dismissed" description="Assets excluded from the Exposures list">
		<span class="tabular-nums">{rows.length}</span>
	</PanelHead>

	{#if loading}
		<div class="flex flex-col gap-2 p-5">
			{#each Array(4) as _, i (i)}
				<Skeleton class="h-9 w-full" />
			{/each}
		</div>
	{:else if error}
		<EmptyState
			icon={TriangleAlert}
			title="Dismissals not loaded"
			description={error}
			class="py-12"
		>
			<Button variant="outline" size="sm" onclick={() => void load(projectId)}>Retry</Button>
		</EmptyState>
	{:else if !rows.length}
		<EmptyState icon={EyeOff} title="No dismissed assets" class="py-12" />
	{:else}
		<div class="divide-y">
			{#each rows as row (row.id)}
				<div class="group flex items-center gap-3 px-5 py-2.5 hover:bg-accent/40">
					<span class="min-w-0 flex-1 truncate font-mono text-xs">{row.host}</span>
					<span class="shrink-0 text-xs text-muted-foreground">
						{row.kind ? interestCatalog.label(row.kind) : 'Every reason'}
					</span>
					<span class="w-28 shrink-0 text-right text-xs text-muted-foreground"
						>{relativeTime(row.created_at)}</span
					>
					{#if may(Feature.TRIAGE)}
						<Button
							variant="ghost"
							size="sm"
							class="h-7 shrink-0 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100"
							disabled={restoring.has(row.id)}
							onclick={() => restore(row)}
						>
							<Undo2 class="size-3.5" />
							Restore
						</Button>
					{/if}
				</div>
			{/each}
		</div>
	{/if}
</Card.Root>
