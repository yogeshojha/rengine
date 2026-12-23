<script lang="ts">
	import { projectsStore } from '$lib/stores/projects.svelte';
	import * as Card from '$lib/components/ui/card/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import { toast } from 'svelte-sonner';
	import type { StepProps } from '$lib/types/onboarding';

	let { next, setFooter }: StepProps = $props();

	let projectName = $state('');
	let busy = $state(false);

	let nameInvalid = $derived(projectName.trim() === '');

	$effect(() => {
		setFooter({
			onNext: handleNext,
			nextLabel: 'Finish setup',
			nextLoading: busy,
			nextLoadingLabel: 'Creating',
			nextDisabled: nameInvalid
		});
	});

	async function handleNext() {
		if (busy) return;
		if (nameInvalid) {
			toast.error('Project name is required');
			return;
		}
		busy = true;
		try {
			const project = await projectsStore.createProject(projectName.trim());
			if (!project) {
				toast.error(projectsStore.error ?? 'Project not created');
				return;
			}
			projectsStore.setActiveProject(project);
			next();
		} catch (e) {
			toast.error(e instanceof Error ? `Project not created. ${e.message}` : 'Project not created');
		} finally {
			busy = false;
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingRow
		label="Name"
		help="Targets, scans and results belong to a project"
		for="setup-project-name"
		class="border-t-0"
	>
		<Input
			id="setup-project-name"
			bind:value={projectName}
			placeholder="Acme Bug Bounty"
			autocomplete="off"
			class="h-8 w-60"
			disabled={busy}
			onkeydown={(e) => e.key === 'Enter' && handleNext()}
		/>
	</SettingRow>
</Card.Root>
