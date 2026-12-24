<script lang="ts">
	import { Button } from '$lib/components/ui/button';
	import * as Sheet from '$lib/components/ui/sheet';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import ListFilter from '@lucide/svelte/icons/list-filter';
	import { isScoped, type TargetScope } from '$lib/utilities/surface-scope';
	import ScopeBar from '../scope-bar.svelte';

	let {
		projectSlug,
		narrow,
		scope,
		known,
		onChange
	}: {
		projectSlug: string;
		narrow: boolean;
		scope: TargetScope;
		known: { id: string; value: string }[];
		onChange: (s: TargetScope) => void;
	} = $props();

	let open = $state(false);
	let draft = $state<TargetScope>({});
	const count = $derived(
		Number(!!scope.targetIds?.length) + Number(!!scope.organizationId) + Number(!!scope.tagId)
	);
</script>

{#if narrow}
	<Button
		variant="outline"
		size="sm"
		class="btn filterButton"
		onclick={() => {
			draft = $state.snapshot(scope);
			open = true;
		}}><ListFilter class="i sm" />Filters{count ? ' (' + count + ')' : ''}</Button
	>
	<Sheet.Root bind:open>
		<Sheet.Content size="sm" class="flex flex-col">
			<Sheet.Header
				><Sheet.Title>Filter dashboard</Sheet.Title><Sheet.Description
					>Only targets matching all selected filters will appear.</Sheet.Description
				></Sheet.Header
			>
			<ScrollArea class="flex-1 min-h-0 px-4">
				<ScopeBar
					{projectSlug}
					allLabel="All targets"
					scope={draft}
					{known}
					confirmSelection
					onChange={(s) => (draft = s)}
				/>
			</ScrollArea>
			<Sheet.Footer>
				<Button
					onclick={() => {
						open = false;
						onChange(draft);
					}}>Apply filters</Button
				>
				<Button variant="ghost" disabled={!isScoped(draft)} onclick={() => (draft = {})}
					>Clear all</Button
				>
			</Sheet.Footer>
		</Sheet.Content>
	</Sheet.Root>
{:else}
	<ScopeBar {projectSlug} allLabel="All targets" {scope} {known} confirmSelection {onChange} />
{/if}
