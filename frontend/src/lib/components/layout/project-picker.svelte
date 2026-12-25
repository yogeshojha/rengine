<script lang="ts">
	import * as Command from '$lib/components/ui/command';
	import Check from '@lucide/svelte/icons/check';
	import Pencil from '@lucide/svelte/icons/pencil';
	import { formatCount } from '$lib/utilities/numbers';
	import { plural } from '$lib/utilities/strings';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import type { Project } from '$lib/types/project';
	import ProjectIcon from '../project-icons.svelte';
	import { projectGroups } from './project-groups';

	let {
		recent = [],
		manage = false,
		onselect
	}: {
		recent?: string[];
		manage?: boolean;
		onselect: (project: Project) => void;
	} = $props();
	let input = $state<HTMLInputElement | null>(null);
	export function focus() {
		input?.focus({ preventScroll: true });
	}
	let query = $state('');
	const groups = $derived(projectGroups(projectsStore.projects, recent, query));
	const activeId = $derived(projectsStore.activeProject?.id);
</script>

<Command.Root
	shouldFilter={false}
	loop
	class="h-auto min-h-0 rounded-none bg-transparent [&_[data-slot=command-input-wrapper]]:h-11 [&_[data-slot=command-input-wrapper]]:shrink-0"
>
	<Command.Input
		bind:ref={input}
		bind:value={query}
		placeholder="Search projects…"
		aria-label="Search projects"
		class="text-sm"
	/>
	<Command.List class="max-h-[min(330px,45dvh)] p-1">
		{#if !groups.length}
			<p class="text-muted-foreground py-6 text-center text-sm" role="status">
				No matching projects
			</p>
		{/if}
		{#each groups as group (group.title)}
			<Command.Group heading={group.title} class="p-0">
				{#each group.items as project (project.id)}
					{@const current = project.id === activeId}
					{@const count = plural(project.target_count, 'target')}
					<Command.Item
						value={project.id}
						onSelect={() => onselect(project)}
						title={project.name + ' · ' + project.slug + ' · ' + count}
						aria-label={(manage ? 'Rename ' : '') +
							project.name +
							', ' +
							count +
							(current ? ', current project' : '')}
						class="cursor-pointer gap-2.5 rounded-md px-2 py-[7px] text-sm font-medium max-md:min-h-11"
					>
						<span class="bg-sidebar grid size-[25px] shrink-0 place-items-center rounded-md border"
							><ProjectIcon {project} /></span
						>
						<span class="grid min-w-0 flex-1">
							<span class="truncate">{project.name}</span>
							{#if manage}<span class="text-muted-foreground truncate text-xs font-normal"
									>{project.slug}</span
								>{/if}
						</span>
						<span class="text-muted-foreground text-xs font-normal tabular-nums"
							>{formatCount(project.target_count)}</span
						>
						{#if manage}<Pencil class="size-3.5" />{:else if current}<Check
								class="size-4 text-primary"
							/>{:else}<span class="size-4 shrink-0"></span>{/if}
					</Command.Item>
				{/each}
			</Command.Group>
		{/each}
	</Command.List>
</Command.Root>
