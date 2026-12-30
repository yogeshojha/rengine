<script lang="ts">
	import { tick } from 'svelte';
	import { toast } from 'svelte-sonner';
	import * as Dialog from '$lib/components/ui/dialog';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { Label } from '$lib/components/ui/label';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import { PROJECT_NAME_MAX } from '$lib/constants';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import type { Project } from '$lib/types/project';
	import ProjectPicker from './project-picker.svelte';

	let { open = $bindable(false) }: { open: boolean } = $props();
	let selected = $state<Project | null>(null);
	let name = $state('');
	let busy = $state(false);
	let error = $state('');
	let input = $state<HTMLInputElement | null>(null);
	async function edit(project: Project) {
		selected = project;
		name = project.name;
		error = '';
		await tick();
		input?.select();
	}
	async function save(e: SubmitEvent) {
		e.preventDefault();
		if (!selected || busy || !name.trim() || name.trim() === selected.name) return;
		busy = true;
		error = '';
		try {
			await projectsStore.renameProject(selected.id, name.trim());
			toast.success('Project renamed');
			open = false;
		} catch (e) {
			error = e instanceof Error ? e.message : 'Project could not be renamed';
		} finally {
			busy = false;
		}
	}
</script>

<Dialog.Root
	bind:open
	onOpenChangeComplete={(v) => {
		if (!v) selected = null;
	}}
>
	<Dialog.Content size="sm" class="gap-0 overflow-hidden p-0">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>{selected ? 'Rename project' : 'Manage projects'}</Dialog.Title>
			<Dialog.Description
				>{selected
					? 'Project name changes apply to all members. Existing links remain valid.'
					: 'No project selected'}</Dialog.Description
			>
		</Dialog.Header>
		{#if selected}
			<form onsubmit={save}>
				<div class="grid gap-2 px-6 py-5">
					<Label for="rename-project">Project name</Label>
					<Input
						id="rename-project"
						bind:ref={input}
						bind:value={name}
						maxlength={PROJECT_NAME_MAX}
						disabled={busy}
						required
					/>
					{#if error}<p role="alert" class="text-destructive text-xs">{error}</p>{/if}
				</div>
				<Dialog.Footer class="border-t px-6 py-4">
					<Button type="button" variant="outline" disabled={busy} onclick={() => (selected = null)}
						>Back</Button
					>
					<LoadingButton
						type="submit"
						loading={busy}
						loadingLabel="Saving"
						disabled={busy || !name.trim() || name.trim() === selected.name}
						>Save changes</LoadingButton
					>
				</Dialog.Footer>
			</form>
		{:else}
			<ProjectPicker manage onselect={edit} />
		{/if}
	</Dialog.Content>
</Dialog.Root>
