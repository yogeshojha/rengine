<script lang="ts">
	import { Switch } from '$lib/components/ui/switch/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import type { Project } from '$lib/types/project';

	interface Props {
		projects: readonly Project[];
		selected: string[];
		disabled?: boolean;
	}

	let { projects, selected = $bindable([]), disabled = false }: Props = $props();

	const uid = $props.id();

	function toggle(id: string, on: boolean) {
		selected = on ? [...selected.filter((s) => s !== id), id] : selected.filter((s) => s !== id);
	}
</script>

{#if projects.length === 0}
	<p class="rounded-lg border px-3 py-2.5 text-sm text-muted-foreground">No projects</p>
{:else}
	<div class="overflow-hidden rounded-lg border">
		<ScrollArea class="[&_[data-slot=scroll-area-viewport]]:max-h-64">
			<div class="divide-y" role="group" aria-label="Projects">
				{#each projects as project (project.id)}
					<label
						class="flex items-center justify-between gap-4 px-3 py-2.5"
						for="{uid}-{project.id}"
					>
						<span class="min-w-0 flex-1 text-sm font-medium wrap-anywhere">{project.name}</span>
						<Switch
							id="{uid}-{project.id}"
							checked={selected.includes(project.id)}
							onCheckedChange={(v) => toggle(project.id, v)}
							{disabled}
						/>
					</label>
				{/each}
			</div>
		</ScrollArea>
	</div>
{/if}
