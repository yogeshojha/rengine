<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import Plus from '@lucide/svelte/icons/plus';
	import Check from '@lucide/svelte/icons/check';
	import Building2 from '@lucide/svelte/icons/building-2';
	import { Badge } from '$lib/components/ui/badge';
	import * as Popover from '$lib/components/ui/popover';
	import * as Command from '$lib/components/ui/command';
	import * as HoverCard from '$lib/components/ui/hover-card';
	import { targetsApi } from '$lib/api/targets';
	import { targetsStore } from '$lib/stores/targets.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { toast } from 'svelte-sonner';
	import type { OrganizationSummary } from '$lib/types/target';

	interface Props {
		targetId: string;
		currentOrgs: OrganizationSummary[];
		maxVisible?: number;
		onChange?: (patch: { organizations: OrganizationSummary[] }) => void;
	}

	let { targetId, currentOrgs, maxVisible = 2, onChange }: Props = $props();

	function applyPatch(patch: { organizations: OrganizationSummary[] }) {
		targetsStore.optimisticUpdateTarget(targetId, patch);
		onChange?.(patch);
	}

	let open = $state(false);
	let searchValue = $state('');
	let isUpdating = $state(false);

	let availableOrgs = $derived(
		targetsStore.organizations.map((o) => ({
			id: o.id,
			name: o.name,
			slug: o.slug
		}))
	);

	let appliedIds = $derived(new Set(currentOrgs.map((o) => o.id)));

	let filteredOrgs = $derived(
		searchValue.trim()
			? availableOrgs.filter((o) => o.name.toLowerCase().includes(searchValue.toLowerCase()))
			: availableOrgs
	);

	let showCreateOption = $derived(
		searchValue.trim() !== '' &&
			!availableOrgs.some((o) => o.name.toLowerCase() === searchValue.toLowerCase())
	);

	let visibleOrgs = $derived(currentOrgs.slice(0, maxVisible));
	let overflowOrgs = $derived(currentOrgs.slice(maxVisible));
	let hasOverflow = $derived(overflowOrgs.length > 0);

	async function toggleOrg(org: OrganizationSummary) {
		if (isUpdating) return;
		const previous = [...currentOrgs];
		const isApplied = appliedIds.has(org.id);
		const newOrgs = isApplied ? previous.filter((o) => o.id !== org.id) : [...previous, org];
		const newOrgNames = newOrgs.map((o) => o.name);

		applyPatch({ organizations: newOrgs });
		isUpdating = true;

		try {
			await targetsApi.update(targetId, { organization_names: newOrgNames });
		} catch {
			applyPatch({ organizations: previous });
			toast.error('Organizations not updated');
		} finally {
			isUpdating = false;
		}
	}

	async function handleCreate() {
		const projectSlug = projectsStore.activeProject?.slug;
		if (!projectSlug || !searchValue.trim()) return;

		const orgName = searchValue.trim();
		const previous = [...currentOrgs];
		isUpdating = true;

		try {
			const newOrg = await targetsStore.createOrganization(projectSlug, orgName);
			if (!newOrg) {
				toast.error('Organization not created');
				return;
			}

			const newOrgSummary = { id: newOrg.id, name: newOrg.name, slug: newOrg.slug };
			applyPatch({ organizations: [...previous, newOrgSummary] });

			try {
				await targetsApi.update(targetId, {
					organization_names: [...previous.map((o) => o.name), orgName]
				});
			} catch {
				applyPatch({ organizations: previous });
				toast.error('Organization not applied');
				return;
			}

			searchValue = '';
			toast.success('Organization created');
		} finally {
			isUpdating = false;
		}
	}

	function handleOpenChange(isOpen: boolean) {
		open = isOpen;
		if (isOpen) void targetsStore.fetchOrganizations(projectsStore.activeProject?.slug);
		else searchValue = '';
	}
</script>

<div class="flex items-center gap-1.5 min-w-0">
	{#if visibleOrgs.length > 0}
		{#each visibleOrgs as org (org.id)}
			<Badge variant="outline" class="text-xs font-normal gap-1 max-w-[100px] shrink-0">
				<Building2 class="h-3 w-3 shrink-0" />
				<span class="truncate">{org.name}</span>
			</Badge>
		{/each}

		{#if hasOverflow}
			<HoverCard.Root>
				<HoverCard.Trigger>
					<Badge variant="outline" class="text-xs font-normal shrink-0 cursor-default">
						+{overflowOrgs.length}
					</Badge>
				</HoverCard.Trigger>
				<HoverCard.Content class="w-auto max-w-[280px] p-3" align="start">
					<div class="flex flex-wrap gap-1.5">
						{#each overflowOrgs as org (org.id)}
							<Badge variant="outline" class="text-xs font-normal gap-1">
								<Building2 class="h-3 w-3 shrink-0" />
								{org.name}
							</Badge>
						{/each}
					</div>
				</HoverCard.Content>
			</HoverCard.Root>
		{/if}
	{/if}

	{#if may(Feature.TARGETS)}
		<Popover.Root {open} onOpenChange={handleOpenChange}>
			<Popover.Trigger>
				{#snippet child({ props })}
					{#if currentOrgs.length === 0}
						<button
							{...props}
							class="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground border border-dashed border-border/60 hover:border-border rounded-md h-6 px-2 transition-colors cursor-pointer"
						>
							<Plus class="h-3 w-3" />
							Org
						</button>
					{:else}
						<button
							{...props}
							aria-label="Manage organizations"
							class="inline-flex items-center justify-center h-5 w-5 rounded-full text-muted-foreground hover:text-foreground hover:bg-muted transition-colors cursor-pointer shrink-0"
						>
							<Plus class="h-3 w-3" />
						</button>
					{/if}
				{/snippet}
			</Popover.Trigger>
			<Popover.Content class="w-[240px] p-0" align="start">
				<Command.Root shouldFilter={false}>
					<Command.Input placeholder="Search or create organizations" bind:value={searchValue} />
					<Command.List class="max-h-80">
						<Command.Empty>
							{#if !showCreateOption}
								<div class="flex flex-col items-center gap-1 py-2">
									<Building2 class="h-4 w-4 text-muted-foreground" />
									<span class="text-sm text-muted-foreground">No organizations</span>
								</div>
							{/if}
						</Command.Empty>
						<Command.Group>
							{#each filteredOrgs as org (org.id)}
								{@const isApplied = appliedIds.has(org.id)}
								<Command.Item
									value={org.id}
									onSelect={() => toggleOrg(org)}
									class="flex items-start gap-2"
									disabled={isUpdating}
								>
									<span class="flex h-5 shrink-0 items-center">
										<Building2 class="size-3.5 text-muted-foreground" />
									</span>
									<span class="min-w-0 flex-1 leading-5 wrap-anywhere">{org.name}</span>
									{#if isApplied}
										<span class="flex h-5 shrink-0 items-center">
											<Check class="size-4 text-primary" />
										</span>
									{/if}
								</Command.Item>
							{/each}
						</Command.Group>

						{#if showCreateOption}
							<Command.Group>
								<Command.Item
									value="__create__"
									onSelect={handleCreate}
									class="flex items-center gap-2 text-primary"
									disabled={isUpdating}
								>
									<Plus class="h-4 w-4" />
									<span>Create "<span class="font-medium">{searchValue}</span>"</span>
								</Command.Item>
							</Command.Group>
						{/if}
					</Command.List>
				</Command.Root>
			</Popover.Content>
		</Popover.Root>
	{/if}
</div>
