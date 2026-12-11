<script lang="ts">
	import { toast } from 'svelte-sonner';
	import { authApi } from '$lib/api/auth';
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import FormField from '$lib/components/form-field.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import PasswordField from '$lib/components/password-field.svelte';
	import { MIN_PASSWORD_LENGTH } from '$lib/constants';

	let { open = $bindable(false) }: { open?: boolean } = $props();

	let current = $state('');
	let next = $state('');
	let confirm = $state('');
	let touched = $state({ next: false, confirm: false });
	let saving = $state(false);
	let failure = $state('');

	const nextError = $derived(
		touched.next && next.length > 0 && next.length < MIN_PASSWORD_LENGTH
			? `At least ${MIN_PASSWORD_LENGTH} characters`
			: ''
	);
	const confirmError = $derived(
		touched.confirm && confirm.length > 0 && confirm !== next ? 'Passwords do not match' : ''
	);
	const valid = $derived(!!current && next.length >= MIN_PASSWORD_LENGTH && confirm === next);

	$effect(() => {
		if (open) return;
		current = '';
		next = '';
		confirm = '';
		touched = { next: false, confirm: false };
		failure = '';
	});

	async function submit() {
		touched = { next: true, confirm: true };
		if (!valid) return;
		saving = true;
		failure = '';
		try {
			await authApi.changePassword({ current_password: current, new_password: next });
			toast.success('Password changed');
			open = false;
		} catch (error) {
			failure = error instanceof Error ? error.message : 'Password not changed';
		} finally {
			saving = false;
		}
	}
</script>

<Dialog.Root bind:open={() => open, (value) => (value || !saving) && (open = value)}>
	<Dialog.Content size="sm" class="gap-0 p-0">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>Change password</Dialog.Title>
			<Dialog.Description>Every other session of this account is signed out</Dialog.Description>
		</Dialog.Header>
		<form
			onsubmit={(e) => {
				e.preventDefault();
				void submit();
			}}
		>
			<div class="flex flex-col gap-4 px-6 py-5">
				<FormField label="Current password" error={failure || undefined}>
					{#snippet children({ id })}
						<PasswordField
							{id}
							autocomplete="current-password"
							disabled={saving}
							invalid={!!failure}
							bind:value={current}
							oninput={() => (failure = '')}
						/>
					{/snippet}
				</FormField>
				<FormField
					label="New password"
					description="At least {MIN_PASSWORD_LENGTH} characters"
					error={nextError || undefined}
				>
					{#snippet children({ id })}
						<PasswordField
							{id}
							autocomplete="new-password"
							disabled={saving}
							invalid={!!nextError}
							bind:value={next}
							onblur={() => (touched.next = true)}
						/>
					{/snippet}
				</FormField>
				<FormField label="Confirm new password" error={confirmError || undefined}>
					{#snippet children({ id })}
						<PasswordField
							{id}
							autocomplete="new-password"
							disabled={saving}
							invalid={!!confirmError}
							bind:value={confirm}
							onblur={() => (touched.confirm = true)}
						/>
					{/snippet}
				</FormField>
			</div>
			<Dialog.Footer class="border-t px-6 py-4">
				<Button type="button" variant="outline" disabled={saving} onclick={() => (open = false)}>
					Cancel
				</Button>
				<LoadingButton type="submit" loading={saving} loadingLabel="Changing" disabled={!valid}>
					Change password
				</LoadingButton>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
