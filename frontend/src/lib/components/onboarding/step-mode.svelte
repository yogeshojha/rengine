<script lang="ts">
	import * as Card from '$lib/components/ui/card/index.js';
	import SettingChoice, { type ChoiceOption } from '$lib/components/settings/setting-choice.svelte';
	import { instanceSettingsApi } from '$lib/api/instanceSettings';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { InstanceMode, MODE_LABELS, coerceInstanceMode } from '$lib/config/capabilities';
	import { toast } from 'svelte-sonner';
	import type { StepProps } from '$lib/types/onboarding';

	let { data, next, setFooter }: StepProps = $props();

	const MODES: ChoiceOption<InstanceMode>[] = [
		{
			value: InstanceMode.BugBounty,
			label: MODE_LABELS[InstanceMode.BugBounty],
			help: 'Adds Bounty Hub, bug bounty platforms, program watches and recon presets'
		},
		{
			value: InstanceMode.Corporate,
			label: MODE_LABELS[InstanceMode.Corporate],
			help: 'Bounty Hub, bug bounty platforms and program watches are hidden'
		}
	];

	let selected = $state<InstanceMode>(coerceInstanceMode(data.mode));
	let busy = $state(false);

	$effect(() => {
		setFooter({ onNext: handleNext, nextLabel: 'Continue', nextLoading: busy });
	});

	async function handleNext() {
		busy = true;
		try {
			await instanceSettingsApi.update({ mode: selected });
			data.mode = selected;
			capabilitiesStore.setMode(selected);
			toast.success(`Mode set to ${MODE_LABELS[selected]}`);
			next();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Mode not saved');
		} finally {
			busy = false;
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingChoice
		label="Operating mode"
		value={selected}
		options={MODES}
		disabled={busy}
		onChange={(mode) => (selected = mode)}
	/>
	<div class="border-t px-4 py-2.5 text-xs text-muted-foreground">
		The mode can be changed in Settings.
	</div>
</Card.Root>
