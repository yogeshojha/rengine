<script lang="ts">
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import { Button } from '$lib/components/ui/button/index.js';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import CheckStatus from './check-status.svelte';
	import SettingRow from './setting-row.svelte';
	import { NO_RESPONSE } from '$lib/api/client';
	import { UPDATE_STATUS_VIEW, UpdateStatus, availableLabel } from '$lib/config/updates';
	import { updates } from '$lib/stores/updates.svelte';
	import { relativeTimeLong } from '$lib/utilities/dates';

	const update = $derived(updates.current);
	const available = $derived(updates.available);
	const view = $derived(
		update && update.status !== UpdateStatus.AVAILABLE
			? UPDATE_STATUS_VIEW[update.status as keyof typeof UPDATE_STATUS_VIEW]
			: null
	);
	const timed = $derived(
		update?.checked_at &&
			update.status !== UpdateStatus.OFF &&
			update.status !== UpdateStatus.UNSUPPORTED
			? `Checked ${relativeTimeLong(update.checked_at)}`
			: null
	);

	onMount(() => void updates.fetch(true));

	async function check() {
		try {
			await updates.check();
		} catch (e) {
			toast.error(e instanceof Error && e.message ? e.message : NO_RESPONSE);
		}
	}
</script>

{#if update}
	<SettingRow label="Latest release" help="Installed {update.installed}" error={update.error}>
		<div class="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 sm:justify-end">
			{#if available}
				<span class="inline-flex items-center gap-2 text-sm">
					<span class="flex h-5 items-center">
						<span
							class="size-2 shrink-0 rounded-full {available.security ? 'bg-warning' : 'bg-info'}"
							aria-hidden="true"
						></span>
					</span>
					<Button variant="link" class="hit-24 h-auto p-0" onclick={() => updates.show()}>
						{availableLabel(available.latest)}
					</Button>
				</span>
			{:else if view}
				<CheckStatus check={view.check(update)} label={view.label(update)} muted={view.muted} />
			{/if}
			{#if timed}
				<span class="text-xs text-muted-foreground">{timed}</span>
			{/if}
			{#if update.status !== UpdateStatus.UNSUPPORTED}
				<LoadingButton
					variant="outline"
					size="sm"
					loading={updates.checking}
					loadingLabel="Checking"
					disabled={update.status === UpdateStatus.OFF}
					onclick={() => check()}
				>
					Check now
				</LoadingButton>
			{/if}
		</div>
	</SettingRow>
{/if}
