<script lang="ts">
	import { toast } from 'svelte-sonner';
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';
	import ProjectChecklist from './project-checklist.svelte';
	import FeatureChecklist from './feature-checklist.svelte';
	import { usersApi, type UserAccount, type UserAccountUpdate } from '$lib/api/users';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { PROJECT_ACCESS_LABELS } from '$lib/config/users';
	import {
		accessSummary,
		countOffered,
		normalizeFeatures,
		offeredFeatures,
		sameFeatures,
		type Feature
	} from '$lib/config/features';
	import { DiscardGuard } from '$lib/utilities/discard-guard.svelte';

	interface Props {
		user: UserAccount | null;
		onclose: () => void;
		onsaved: (user: UserAccount) => void;
	}

	let { user, onclose, onsaved }: Props = $props();

	let selected = $state<string[]>([]);
	let canCreate = $state(false);
	let features = $state<Feature[]>([]);
	let saving = $state(false);

	const projects = $derived(projectsStore.projects);
	const offered = $derived(offeredFeatures(capabilitiesStore.mode));
	const listed = $derived(new Set(projects.map((p) => p.id)));
	const held = $derived(selected.filter((id) => listed.has(id)));
	const before = $derived(user?.project_ids.filter((id) => listed.has(id)) ?? []);
	const unlisted = $derived(user?.project_ids.filter((id) => !listed.has(id)) ?? []);
	const projectsMoved = $derived(
		held.length !== before.length || held.some((id) => !before.includes(id))
	);
	const createMoved = $derived(!!user && canCreate !== user.can_create_projects);
	const featuresMoved = $derived(!!user && !sameFeatures(features, user.features));
	const dirty = $derived(projectsMoved || createMoved || featuresMoved);
	const guard = new DiscardGuard(
		() => dirty,
		() => onclose()
	);

	$effect(() => {
		if (!user) return;
		selected = [...user.project_ids];
		canCreate = user.can_create_projects;
		features = normalizeFeatures(user.features);
	});

	async function save() {
		if (!user || saving) return;
		if (!dirty) {
			onclose();
			return;
		}
		saving = true;
		let updated = user;
		try {
			if (projectsMoved) updated = await usersApi.setProjects(user.id, [...held, ...unlisted]);
			const patch: UserAccountUpdate = {};
			if (createMoved) patch.can_create_projects = canCreate;
			if (featuresMoved) patch.features = features;
			if (createMoved || featuresMoved) updated = await usersApi.update(user.id, patch);
			onsaved(updated);
			toast.success('Access saved');
			onclose();
		} catch (e) {
			if (updated !== user) onsaved(updated);
			toast.error('Access not saved.', {
				description: e instanceof Error ? e.message : undefined
			});
		} finally {
			saving = false;
		}
	}
</script>

<Dialog.Root open={user !== null} onOpenChange={(next) => !next && !saving && guard.close()}>
	<Dialog.Content class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-lg">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>{PROJECT_ACCESS_LABELS.title}</Dialog.Title>
			<Dialog.Description class="wrap-anywhere">{user?.username}</Dialog.Description>
		</Dialog.Header>
		<ScrollArea
			class="min-h-0 flex-1 [&>[data-slot=scroll-area-viewport]]:max-h-[calc(85vh-12rem)]"
		>
			<div class="flex flex-col gap-6 px-6 py-5">
				<section class="flex flex-col gap-2">
					<span class="text-sm font-medium">Projects</span>
					<ProjectChecklist {projects} bind:selected disabled={saving} />
					<label
						class="flex cursor-pointer items-center justify-between gap-4 rounded-lg border px-4 py-3"
						for="access-create"
					>
						<span class="text-sm font-medium">{PROJECT_ACCESS_LABELS.create}</span>
						<Switch id="access-create" bind:checked={canCreate} disabled={saving} />
					</label>
				</section>
				<FeatureChecklist {offered} bind:selected={features} disabled={saving} />
			</div>
		</ScrollArea>
		<Dialog.Footer class="flex-col gap-3 border-t px-6 py-4 sm:flex-col">
			{#if user}
				<p class="text-xs text-muted-foreground">
					{accessSummary(
						held.length,
						projects.length,
						countOffered(features, offered),
						offered.length,
						user.username
					)}
				</p>
			{/if}
			<div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
				<Button variant="outline" disabled={saving} onclick={() => guard.close()}>Cancel</Button>
				<LoadingButton loading={saving} loadingLabel="Saving" onclick={save}>Save</LoadingButton>
			</div>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>

<UnsavedChangesDialog
	open={guard.asking}
	onOpenChange={(next) => (guard.asking = next)}
	onConfirm={guard.discard}
/>
