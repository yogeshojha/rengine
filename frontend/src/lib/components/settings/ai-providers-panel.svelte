<script lang="ts">
	import { toast } from 'svelte-sonner';
	import EllipsisIcon from '@lucide/svelte/icons/ellipsis';
	import PlusIcon from '@lucide/svelte/icons/plus';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu/index.js';
	import { Badge } from '$lib/components/ui/badge/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import AiProviderDialog from './ai-provider-dialog.svelte';
	import CheckFailure from './check-failure.svelte';
	import CheckStatus from './check-status.svelte';
	import { BODY_ROW, CONNECTION_COL, HEAD_ROW } from './columns';
	import { checkState, type CheckState } from './status';
	import { ai } from '$lib/stores/ai.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { settingsActions } from '$lib/stores/settings-actions.svelte';
	import { relativeTime } from '$lib/utilities/dates';
	import type { AiConnection } from '$lib/types/ai';

	const STATUS_LABEL: Record<CheckState, string> = {
		ok: 'Passed',
		failed: 'Failed',
		untested: 'Not tested',
		off: 'Not tested'
	};

	let dialogOpen = $state(false);
	let editing = $state<AiConnection | null>(null);
	let removing = $state<AiConnection | null>(null);
	let deleting = $state(false);
	let switching = $state<string | null>(null);

	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	const rows = $derived(ai.connections);
	const hasRows = $derived(rows.length > 0);

	function kind(row: AiConnection): string {
		return ai.provider(row.provider)?.label ?? row.provider;
	}

	function keyText(row: AiConnection): string {
		if (row.key_masked) return row.key_masked;
		return ai.provider(row.provider)?.key_optional ? 'No key' : 'Not set';
	}

	function openDialog(row: AiConnection | null) {
		editing = row;
		dialogOpen = true;
	}

	async function use(row: AiConnection) {
		if (row.in_use || !isAdmin) return;
		switching = row.id;
		try {
			if (await ai.use(row.id)) toast.success(`${row.name} in use`);
		} finally {
			switching = null;
		}
	}

	async function test(row: AiConnection) {
		const result = await ai.testConnection(row.id);
		if (!result) return;
		if (result.success) toast.success(result.message);
		else toast.error(result.message);
	}

	async function remove() {
		const row = removing;
		if (!row) return;
		deleting = true;
		try {
			if (await ai.remove(row.id)) {
				toast.success('Provider removed');
				removing = null;
			}
		} finally {
			deleting = false;
		}
	}

	$effect(() => {
		if (!isAdmin || !hasRows) return;
		settingsActions.set(addAction);
		return () => settingsActions.clear(addAction);
	});
</script>

{#snippet addAction()}
	<Button size="sm" onclick={() => openDialog(null)}>
		<PlusIcon class="size-4" />
		Add provider
	</Button>
{/snippet}

{#if !hasRows}
	<div class="flex min-h-14 flex-wrap items-center justify-between gap-3 px-4 py-3">
		<span class="text-sm text-muted-foreground">No providers</span>
		{#if isAdmin}
			<Button size="sm" onclick={() => openDialog(null)}>
				<PlusIcon class="size-4" />
				Add provider
			</Button>
		{/if}
	</div>
{:else}
	<div class="@container/ai w-full" role="table" aria-label="Providers">
		<div class={HEAD_ROW} role="row">
			<div class={CONNECTION_COL.provider} role="columnheader">Provider</div>
			<div class={CONNECTION_COL.model} role="columnheader">Model</div>
			<div class={CONNECTION_COL.key} role="columnheader">Key</div>
			<div class={CONNECTION_COL.status} role="columnheader">Status</div>
			<div class={CONNECTION_COL.actions} role="columnheader"></div>
		</div>
		{#each rows as row (row.id)}
			{@const check = checkState(true, row.last_test_ok)}
			{@const busy = ai.isTesting(row.id)}
			<div class={BODY_ROW} role="row">
				<div class="{CONNECTION_COL.provider} flex flex-col" role="cell">
					<span class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm leading-5 font-medium">
						<span class="min-w-0 wrap-anywhere">{row.name}</span>
						{#if row.in_use}
							<Badge variant="secondary" class="h-5 px-1.5 text-2xs">In use</Badge>
						{/if}
					</span>
					{#if kind(row) !== row.name}
						<span class="text-2xs text-muted-foreground">{kind(row)}</span>
					{/if}
					<span class="font-mono text-2xs wrap-anywhere text-muted-foreground @lg/ai:hidden">
						{row.model}
					</span>
					<CheckFailure message={check === 'failed' ? row.last_test_message : null} />
				</div>
				<div class="{CONNECTION_COL.model} font-mono text-xs wrap-anywhere" role="cell">
					{row.model}
				</div>
				<div class={CONNECTION_COL.key} role="cell">
					<code class="font-mono text-xs text-muted-foreground">{keyText(row)}</code>
				</div>
				<div class="{CONNECTION_COL.status} flex flex-col" role="cell">
					<CheckStatus
						{check}
						label={STATUS_LABEL[check]}
						{busy}
						busyLabel="Testing"
						muted={check !== 'ok' && check !== 'failed'}
					/>
					{#if row.last_test_at && !busy}
						<span class="pl-4 text-2xs text-muted-foreground tabular-nums">
							{relativeTime(row.last_test_at)}
						</span>
					{/if}
				</div>
				<div class={CONNECTION_COL.actions} role="cell">
					{#if isAdmin}
						{#if !row.in_use}
							<Button
								variant="outline"
								size="sm"
								class="hidden h-7 px-2.5 @md/ai:inline-flex"
								disabled={switching !== null}
								onclick={() => use(row)}
							>
								Use
							</Button>
						{/if}
						<DropdownMenu.Root>
							<DropdownMenu.Trigger>
								{#snippet child({ props })}
									<Button
										{...props}
										variant="ghost"
										size="icon"
										class="size-7"
										aria-label="{row.name} actions"
									>
										<EllipsisIcon class="size-4" />
									</Button>
								{/snippet}
							</DropdownMenu.Trigger>
							<DropdownMenu.Content align="end">
								{#if !row.in_use}
									<DropdownMenu.Item disabled={switching !== null} onSelect={() => use(row)}>
										Use
									</DropdownMenu.Item>
								{/if}
								<DropdownMenu.Item onSelect={() => openDialog(row)}>Edit</DropdownMenu.Item>
								<DropdownMenu.Item disabled={busy} onSelect={() => test(row)}>
									Test
								</DropdownMenu.Item>
								<DropdownMenu.Separator />
								<DropdownMenu.Item variant="destructive" onSelect={() => (removing = row)}>
									Remove
								</DropdownMenu.Item>
							</DropdownMenu.Content>
						</DropdownMenu.Root>
					{/if}
				</div>
			</div>
		{/each}
	</div>
{/if}

<AiProviderDialog bind:open={dialogOpen} connection={editing} />

<ConfirmDialog
	open={removing !== null}
	title="Remove provider"
	description={removing ? `Provider ${removing.name} is removed.` : ''}
	confirmLabel="Remove"
	loadingLabel="Removing"
	destructive
	loading={deleting}
	onOpenChange={(open) => {
		if (!open) removing = null;
	}}
	onConfirm={remove}
/>
