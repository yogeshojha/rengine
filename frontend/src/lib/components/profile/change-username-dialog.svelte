<script lang="ts">
	import { toast } from 'svelte-sonner';
	import { auth } from '$lib/stores/auth.svelte';
	import { authApi } from '$lib/api/auth';
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import FormField from '$lib/components/form-field.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import PasswordField from '$lib/components/password-field.svelte';
	import { MIN_USERNAME_LENGTH } from '$lib/constants';

	let { open = $bindable(false) }: { open?: boolean } = $props();

	let username = $state('');
	let password = $state('');
	let touched = $state(false);
	let saving = $state(false);
	let failure = $state('');

	const usernameError = $derived.by(() => {
		if (!touched || !username) return '';
		if (username.length < MIN_USERNAME_LENGTH) return `At least ${MIN_USERNAME_LENGTH} characters`;
		if (username === auth.user?.username) return 'Same as the current username';
		return '';
	});
	const valid = $derived(
		username.length >= MIN_USERNAME_LENGTH && username !== auth.user?.username && !!password
	);

	$effect(() => {
		if (open) return;
		username = '';
		password = '';
		touched = false;
		failure = '';
	});

	async function submit() {
		touched = true;
		if (!valid) return;
		saving = true;
		failure = '';
		try {
			await authApi.changeUsername({ new_username: username, current_password: password });
			await auth.refreshUser();
			toast.success('Username changed');
			open = false;
		} catch (error) {
			failure = error instanceof Error ? error.message : 'Username not changed';
		} finally {
			saving = false;
		}
	}
</script>

<Dialog.Root bind:open={() => open, (next) => (next || !saving) && (open = next)}>
	<Dialog.Content size="sm" class="gap-0 p-0">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>Change username</Dialog.Title>
			<Dialog.Description>Current username {auth.user?.username}</Dialog.Description>
		</Dialog.Header>
		<form
			onsubmit={(e) => {
				e.preventDefault();
				void submit();
			}}
		>
			<div class="flex flex-col gap-4 px-6 py-5">
				<FormField
					label="New username"
					description="At least {MIN_USERNAME_LENGTH} characters"
					error={usernameError || undefined}
				>
					{#snippet children({ id })}
						<Input
							{id}
							type="text"
							autocomplete="username"
							spellcheck={false}
							disabled={saving}
							aria-invalid={usernameError ? true : undefined}
							bind:value={username}
							onblur={() => (touched = true)}
						/>
					{/snippet}
				</FormField>
				<FormField label="Current password" error={failure || undefined}>
					{#snippet children({ id })}
						<PasswordField
							{id}
							autocomplete="current-password"
							disabled={saving}
							invalid={!!failure}
							bind:value={password}
							oninput={() => (failure = '')}
						/>
					{/snippet}
				</FormField>
			</div>
			<Dialog.Footer class="border-t px-6 py-4">
				<Button type="button" variant="outline" disabled={saving} onclick={() => (open = false)}>
					Cancel
				</Button>
				<LoadingButton type="submit" loading={saving} loadingLabel="Changing" disabled={!valid}>
					Change username
				</LoadingButton>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
