<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import CheckIcon from '@lucide/svelte/icons/check';
	import CopyIcon from '@lucide/svelte/icons/copy';
	import DownloadIcon from '@lucide/svelte/icons/download';
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import { Label } from '$lib/components/ui/label/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import CopyButton from '$lib/components/copy-button.svelte';
	import FormField from '$lib/components/form-field.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import OtpInput from '$lib/components/onboarding/otp-input.svelte';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';
	import { twoFactorApi } from '$lib/api/twoFactor';
	import { auth } from '$lib/stores/auth.svelte';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { downloadBlob } from '$lib/utilities/download';
	import { TOTP_DIGITS } from '$lib/constants';

	type Step = 'password' | 'verify' | 'codes';

	let { onChange }: { onChange?: (enabled: boolean) => void } = $props();

	let enabled = $state(false);
	let loading = $state(true);

	let enrolling = $state(false);
	let step = $state<Step>('password');
	let password = $state('');
	let passwordError = $state('');
	let passwordInput = $state<HTMLInputElement | null>(null);
	let secret = $state('');
	let qr = $state('');
	let code = $state('');
	let codeError = $state('');
	let codeInput = $state<HTMLInputElement | null>(null);
	let working = $state(false);
	let backupCodes = $state<string[]>([]);
	let codesSaved = $state(false);
	let copied = $state(false);
	let askClose = $state(false);

	let disabling = $state(false);
	let disableCode = $state('');
	let disableError = $state('');
	let useBackupCode = $state(false);
	let disableWorking = $state(false);
	let disableInput = $state<HTMLInputElement | null>(null);

	const canDisable = $derived(
		useBackupCode ? disableCode.trim().length > 0 : disableCode.length === TOTP_DIGITS
	);
	const unsaved = $derived(
		enrolling && ((step === 'verify' && code.length > 0) || (step === 'codes' && !codesSaved))
	);

	let askLeave = $state(false);
	let pendingNav: (() => void) | null = $state(null);
	let leaving = false;

	beforeNavigate((nav) => {
		if (leaving) {
			leaving = false;
			return;
		}
		if (!unsaved || pendingNav) return;
		nav.cancel();
		pendingNav = () => {
			leaving = true;
			if (nav.to) void goto(nav.to.url);
		};
		askLeave = true;
	});

	$effect(() => {
		if (enrolling && step === 'verify') codeInput?.focus();
	});
	$effect(() => {
		if (!disabling || useBackupCode || !disableInput) return;
		const input = disableInput;
		const frame = requestAnimationFrame(() => input.focus());
		return () => cancelAnimationFrame(frame);
	});

	$effect(() => {
		if (!loading) onChange?.(enabled);
	});

	onMount(async () => {
		try {
			enabled = (await twoFactorApi.status()).enabled;
		} catch (error) {
			toast.error(error instanceof Error ? error.message : 'Two-factor status not loaded');
		} finally {
			loading = false;
		}
	});

	function startEnroll() {
		step = 'password';
		password = '';
		passwordError = '';
		enrolling = true;
	}

	function endEnroll() {
		enrolling = false;
		askClose = false;
		password = '';
		secret = '';
		qr = '';
		code = '';
		codeError = '';
		backupCodes = [];
		codesSaved = false;
	}

	function closeEnroll() {
		if (working) return;
		if (unsaved) askClose = true;
		else endEnroll();
	}

	async function prepare() {
		if (!password) return;
		working = true;
		passwordError = '';
		try {
			const res = await twoFactorApi.setup(password);
			password = '';
			secret = res.secret;
			qr = res.qr;
			code = '';
			step = 'verify';
		} catch (error) {
			passwordError = error instanceof Error ? error.message : 'Two-factor setup not started';
		} finally {
			working = false;
		}
		if (passwordError) {
			await tick();
			passwordInput?.focus();
			passwordInput?.select();
		}
	}

	async function verify() {
		if (code.length !== TOTP_DIGITS) return;
		working = true;
		codeError = '';
		try {
			const res = await twoFactorApi.verify(code);
			enabled = res.enabled;
			backupCodes = res.backup_codes;
			codesSaved = false;
			step = 'codes';
			await auth.refreshUser();
			toast.success('Two-factor authentication enabled');
		} catch (error) {
			codeError = error instanceof Error ? error.message : 'Invalid code';
		} finally {
			working = false;
		}
	}

	async function copyCodes() {
		if (await writeClipboard(backupCodes.join('\n'))) {
			copied = true;
			codesSaved = true;
			setTimeout(() => (copied = false), 2000);
		} else {
			toast.error('Backup codes not copied');
		}
	}

	function downloadCodes() {
		downloadBlob('rengine-backup-codes.txt', backupCodes.join('\n') + '\n');
		codesSaved = true;
	}

	function startDisable() {
		disableCode = '';
		disableError = '';
		useBackupCode = false;
		disabling = true;
	}

	function switchDisableMode() {
		useBackupCode = !useBackupCode;
		disableCode = '';
		disableError = '';
	}

	async function disable() {
		if (!canDisable) return;
		disableWorking = true;
		disableError = '';
		try {
			const res = await twoFactorApi.disable(disableCode.trim());
			enabled = res.enabled;
			disabling = false;
			await auth.refreshUser();
			toast.success('Two-factor authentication disabled');
		} catch (error) {
			disableError = error instanceof Error ? error.message : 'Invalid code';
		} finally {
			disableWorking = false;
		}
	}
</script>

<svelte:window
	onbeforeunload={(e) => {
		if (unsaved) e.preventDefault();
	}}
/>

<SettingRow label="Two-factor authentication" help="A time-based one-time code at login">
	{#if loading}
		<Skeleton class="h-8 w-32" />
	{:else}
		<span class="text-sm text-muted-foreground">{enabled ? 'On' : 'Off'}</span>
		{#if enabled}
			<Button variant="outline" size="sm" onclick={startDisable}>Disable</Button>
		{:else}
			<Button variant="outline" size="sm" onclick={startEnroll}>Enable</Button>
		{/if}
	{/if}
</SettingRow>

<Dialog.Root bind:open={() => enrolling, (next) => (next ? (enrolling = true) : closeEnroll())}>
	<Dialog.Content size="md" class="gap-0 p-0" showCloseButton={step !== 'codes'}>
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>
				{step === 'codes' ? 'Backup codes' : 'Enable two-factor authentication'}
			</Dialog.Title>
			<Dialog.Description>
				{#if step === 'password'}
					A time-based one-time code at login
				{:else if step === 'verify'}
					Scan the code with an authenticator app or enter the setup key
				{:else}
					Shown once. Each code is valid for one login.
				{/if}
			</Dialog.Description>
		</Dialog.Header>

		{#if step === 'password'}
			<form
				onsubmit={(e) => {
					e.preventDefault();
					void prepare();
				}}
			>
				<div class="px-6 py-5">
					<FormField label="Current password" error={passwordError || undefined}>
						{#snippet children({ id })}
							<PasswordField
								{id}
								autocomplete="current-password"
								disabled={working}
								invalid={!!passwordError}
								bind:ref={passwordInput}
								bind:value={password}
								oninput={() => (passwordError = '')}
							/>
						{/snippet}
					</FormField>
				</div>
				<Dialog.Footer class="border-t px-6 py-4">
					<Button type="button" variant="outline" disabled={working} onclick={closeEnroll}>
						Cancel
					</Button>
					<LoadingButton
						type="submit"
						loading={working}
						loadingLabel="Preparing"
						disabled={!password}
					>
						Continue
					</LoadingButton>
				</Dialog.Footer>
			</form>
		{:else if step === 'verify'}
			<form
				onsubmit={(e) => {
					e.preventDefault();
					void verify();
				}}
			>
				<div class="grid gap-6 px-6 py-5 sm:grid-cols-[auto_minmax(0,1fr)] sm:items-start">
					<img
						src={qr}
						alt="Two-factor enrollment QR code"
						class="size-40 justify-self-center rounded-md border bg-white p-2"
					/>
					<div class="flex min-w-0 flex-col gap-4">
						<div class="flex flex-col gap-2">
							<Label>Setup key</Label>
							<div class="flex items-center gap-1.5">
								<code
									class="block min-w-0 flex-1 rounded-md bg-muted px-3 py-2 font-mono text-xs break-all select-all"
								>
									{secret}
								</code>
								<CopyButton value={secret} />
							</div>
						</div>
						<FormField label="Verification code" error={codeError || undefined}>
							{#snippet children({ id })}
								<OtpInput
									{id}
									bind:inputRef={codeInput}
									value={code}
									onValueChange={(v) => {
										code = v;
										codeError = '';
									}}
									disabled={working}
								/>
							{/snippet}
						</FormField>
					</div>
				</div>
				<Dialog.Footer class="border-t px-6 py-4">
					<Button type="button" variant="outline" disabled={working} onclick={closeEnroll}>
						Cancel
					</Button>
					<LoadingButton
						type="submit"
						loading={working}
						loadingLabel="Verifying"
						disabled={code.length !== TOTP_DIGITS}
					>
						Verify and enable
					</LoadingButton>
				</Dialog.Footer>
			</form>
		{:else}
			<div class="flex flex-col gap-4 px-6 py-5">
				<div
					class="grid grid-cols-2 gap-x-6 gap-y-2 rounded-md border-l-2 border-warning bg-muted p-4 font-mono text-sm"
				>
					{#each backupCodes as backup (backup)}
						<span class="tabular-nums select-all">{backup}</span>
					{/each}
				</div>
				<div class="flex flex-wrap items-center gap-2">
					<Button size="sm" variant="outline" onclick={copyCodes}>
						{#if copied}
							<CheckIcon class="size-4" />
							Copied
						{:else}
							<CopyIcon class="size-4" />
							Copy codes
						{/if}
					</Button>
					<Button size="sm" variant="outline" onclick={downloadCodes}>
						<DownloadIcon class="size-4" />
						Download codes
					</Button>
				</div>
			</div>
			<Dialog.Footer class="border-t px-6 py-4">
				<Button onclick={closeEnroll}>Done</Button>
			</Dialog.Footer>
		{/if}
	</Dialog.Content>
</Dialog.Root>

<ConfirmDialog
	open={disabling}
	title="Disable two-factor authentication"
	description="The second factor and its backup codes are removed."
	confirmLabel="Disable two-factor"
	loadingLabel="Disabling"
	destructive
	loading={disableWorking}
	confirmDisabled={!canDisable}
	onOpenChange={(next) => {
		if (!next && !disableWorking) disabling = false;
	}}
	onConfirm={disable}
>
	<form
		class="flex flex-col gap-2"
		onsubmit={(e) => {
			e.preventDefault();
			void disable();
		}}
	>
		{#if useBackupCode}
			<FormField label="Backup code" error={disableError || undefined}>
				{#snippet children({ id })}
					<Input
						{id}
						type="text"
						autocomplete="one-time-code"
						placeholder="0000-0000"
						class="max-w-48 font-mono"
						disabled={disableWorking}
						aria-invalid={disableError ? true : undefined}
						bind:value={disableCode}
						oninput={() => (disableError = '')}
					/>
				{/snippet}
			</FormField>
		{:else}
			<FormField label="Authentication code" error={disableError || undefined}>
				{#snippet children({ id })}
					<OtpInput
						{id}
						bind:inputRef={disableInput}
						value={disableCode}
						onValueChange={(v) => {
							disableCode = v;
							disableError = '';
						}}
						disabled={disableWorking}
					/>
				{/snippet}
			</FormField>
		{/if}
		<Button
			type="button"
			variant="link"
			size="sm"
			class="hit-24 h-auto self-start p-0 text-muted-foreground"
			disabled={disableWorking}
			onclick={switchDisableMode}
		>
			{useBackupCode ? 'Use the authenticator app' : 'Use a backup code'}
		</Button>
	</form>
</ConfirmDialog>

<UnsavedChangesDialog
	open={askClose}
	title={step === 'codes' ? 'Backup codes not saved' : 'Discard two-factor setup'}
	description={step === 'codes' ? 'The codes are shown once.' : 'Enrollment is discarded.'}
	confirmLabel={step === 'codes' ? 'Close without saving' : 'Discard setup'}
	cancelLabel={step === 'codes' ? 'Back' : 'Continue setup'}
	onOpenChange={(next) => (askClose = next)}
	onConfirm={endEnroll}
/>

<UnsavedChangesDialog
	bind:open={askLeave}
	title={step === 'codes' ? 'Backup codes not saved' : 'Discard two-factor setup'}
	description={step === 'codes' ? 'The codes are shown once.' : 'Enrollment is discarded.'}
	confirmLabel={step === 'codes' ? 'Leave' : 'Discard setup'}
	cancelLabel={step === 'codes' ? 'Back' : 'Continue setup'}
	onOpenChange={(next) => {
		askLeave = next;
		if (!next) pendingNav = null;
	}}
	onConfirm={() => {
		askLeave = false;
		const resume = pendingNav;
		pendingNav = null;
		resume?.();
	}}
/>
