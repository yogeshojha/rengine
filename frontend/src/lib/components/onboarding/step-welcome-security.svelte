<script lang="ts">
	import { onMount } from 'svelte';
	import * as Card from '$lib/components/ui/card/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import TimezonePicker from '$lib/components/settings/timezone-picker.svelte';
	import ChangePasswordDialog from '$lib/components/profile/change-password-dialog.svelte';
	import { toast } from 'svelte-sonner';
	import { instanceSettingsApi } from '$lib/api/instanceSettings';
	import { PRODUCT_NAME } from '$lib/constants';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import type { StepProps } from '$lib/types/onboarding';

	let { data, next, setFooter }: StepProps = $props();

	let instanceName = $state(data.instanceName || PRODUCT_NAME);
	let timezone = $state('');
	let passwordOpen = $state(false);
	let busy = $state(false);

	onMount(() => {
		instanceSettingsApi
			.get()
			.then((s) => (timezone = s.timezone))
			.catch(() => {});
	});

	$effect(() => {
		setFooter({
			onNext: handleNext,
			nextLoading: busy,
			nextDisabled: !instanceName.trim()
		});
	});

	async function handleNext() {
		if (!instanceName.trim()) {
			toast.error('Instance name is required');
			return;
		}
		busy = true;
		try {
			await instanceSettingsApi.update({
				instance_name: instanceName.trim(),
				...(timezone ? { timezone } : {})
			});
			capabilitiesStore.setInstanceName(instanceName.trim());
			data.instanceName = instanceName.trim();
			next();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Settings not saved');
		} finally {
			busy = false;
		}
	}
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingSection title="Instance">
		<SettingRow label="Name" help="Shown in browser tab titles" for="setup-instance-name">
			<Input
				id="setup-instance-name"
				bind:value={instanceName}
				placeholder={PRODUCT_NAME}
				maxlength={120}
				autocomplete="off"
				class="h-8 w-60"
				disabled={busy}
			/>
		</SettingRow>
		<SettingRow label="Time zone" help="Schedules and What's new dates" for="setup-timezone">
			<TimezonePicker
				id="setup-timezone"
				value={timezone}
				disabled={busy || !timezone}
				onChange={(zone) => (timezone = zone)}
			/>
		</SettingRow>
	</SettingSection>
	<SettingSection title="Administrator">
		<SettingRow label="Password">
			<Button variant="outline" size="sm" disabled={busy} onclick={() => (passwordOpen = true)}>
				Change
			</Button>
		</SettingRow>
	</SettingSection>
</Card.Root>

<ChangePasswordDialog bind:open={passwordOpen} />
