<script lang="ts">
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import ProjectNameForm from './project-name-form.svelte';

	let { open }: { open: boolean } = $props();

	let nameInput = $state<HTMLInputElement | null>(null);
</script>

<Dialog.Root {open} onOpenChange={() => {}}>
	<Dialog.Content
		size="sm"
		showCloseButton={false}
		interactOutsideBehavior="ignore"
		escapeKeydownBehavior="ignore"
		onOpenAutoFocus={(e) => {
			e.preventDefault();
			nameInput?.focus();
		}}
		class="gap-0 p-0"
	>
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>Create project</Dialog.Title>
			<Dialog.Description>At least one project is required</Dialog.Description>
		</Dialog.Header>

		<ProjectNameForm bind:input={nameInput}>
			{#snippet actions({ submitting, valid })}
				<Dialog.Footer class="border-t px-6 py-4">
					<LoadingButton
						type="submit"
						loading={submitting}
						loadingLabel="Creating"
						disabled={!valid}
					>
						Create project
					</LoadingButton>
				</Dialog.Footer>
			{/snippet}
		</ProjectNameForm>
	</Dialog.Content>
</Dialog.Root>
