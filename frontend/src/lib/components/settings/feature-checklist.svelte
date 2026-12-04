<script lang="ts">
	import { Button } from '$lib/components/ui/button/index.js';
	import { Checkbox } from '$lib/components/ui/checkbox/index.js';
	import { Label } from '$lib/components/ui/label/index.js';
	import SectionHead from '$lib/components/section-head.svelte';
	import {
		countOffered,
		DEFAULT_FEATURES,
		FEATURE_GROUPS,
		sameFeatures,
		withOffered,
		type Feature,
		type FeatureSpec
	} from '$lib/config/features';

	interface Props {
		offered: readonly FeatureSpec[];
		selected: Feature[];
		disabled?: boolean;
	}

	let { offered, selected = $bindable([]), disabled = false }: Props = $props();

	const groups = $derived(
		FEATURE_GROUPS.map((group) => ({
			...group,
			features: offered.filter((f) => f.group === group.key)
		})).filter((group) => group.features.length > 0)
	);
	const every = $derived(offered.map((f) => f.key));
	const held = $derived(countOffered(selected, offered));
	const defaults = $derived(withOffered(selected, offered, DEFAULT_FEATURES));

	function set(next: readonly string[]) {
		selected = withOffered(selected, offered, next);
	}

	function toggle(key: Feature, on: boolean) {
		const rest = selected.filter((k) => k !== key);
		selected = withOffered(selected, offered, on ? [...rest, key] : rest);
	}
</script>

<div class="flex flex-col gap-4">
	<div class="flex flex-wrap items-center justify-between gap-2">
		<span class="text-sm font-medium">Features</span>
		<div class="flex flex-wrap items-center gap-1">
			<Button
				variant="ghost"
				size="xs"
				disabled={disabled || held === offered.length}
				onclick={() => set(every)}
			>
				Select all
			</Button>
			<Button
				variant="ghost"
				size="xs"
				disabled={disabled || sameFeatures(selected, defaults)}
				onclick={() => set(DEFAULT_FEATURES)}
			>
				Defaults
			</Button>
			<Button variant="ghost" size="xs" disabled={disabled || held === 0} onclick={() => set([])}>
				Clear
			</Button>
		</div>
	</div>
	{#each groups as group (group.key)}
		<section class="flex flex-col gap-2">
			<SectionHead title={group.label} />
			<div class="divide-y overflow-hidden rounded-lg border" role="group" aria-label={group.label}>
				{#each group.features as spec (spec.key)}
					<Label
						class="flex cursor-pointer items-start gap-3 px-3 py-2.5 font-normal transition-colors hover:bg-muted/40"
					>
						<span class="flex h-5 items-center">
							<Checkbox
								checked={selected.includes(spec.key)}
								onCheckedChange={(v) => toggle(spec.key, v === true)}
								{disabled}
							/>
						</span>
						<span class="flex min-w-0 flex-1 flex-col gap-0.5">
							<span class="text-sm leading-5 font-medium">{spec.label}</span>
							<span class="text-xs leading-4 text-muted-foreground">{spec.help}</span>
						</span>
					</Label>
				{/each}
			</div>
		</section>
	{/each}
</div>
