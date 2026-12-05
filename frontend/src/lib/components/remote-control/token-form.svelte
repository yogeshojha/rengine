<script lang="ts">
	import PasswordField from '$lib/components/password-field.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import FormField from '$lib/components/form-field.svelte';
	import { remoteControl } from '$lib/stores/remote-control.svelte';
	import { CHANNEL_META, type ChannelKind } from '$lib/config/channels';

	interface Props {
		channel: ChannelKind;
		action: string;
		token?: string;
		onDone?: () => void;
	}

	let { channel, action, token = $bindable(''), onDone }: Props = $props();
	let error = $state<string | null>(null);

	const meta = $derived(CHANNEL_META[channel]);

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		if (!token.trim()) return;
		error = await remoteControl.connect(token.trim());
		if (!error) {
			token = '';
			onDone?.();
		}
	}
</script>

<form onsubmit={submit}>
	<FormField label="Bot token" error={error ?? undefined}>
		{#snippet children({ id })}
			<div class="flex flex-wrap gap-2">
				<div class="min-w-0 flex-1">
					<PasswordField
						{id}
						bind:value={token}
						autocomplete="off"
						noun="token"
						mono
						placeholder={meta.tokenPlaceholder}
						invalid={!!error}
						oninput={() => (error = null)}
					/>
				</div>
				<LoadingButton
					type="submit"
					loading={remoteControl.isSaving}
					loadingLabel="Checking"
					disabled={!token.trim()}
				>
					{action}
				</LoadingButton>
			</div>
		{/snippet}
	</FormField>
</form>
