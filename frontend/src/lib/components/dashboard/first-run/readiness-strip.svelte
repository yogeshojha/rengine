<script lang="ts">
	import { toast } from 'svelte-sonner';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import { Button } from '$lib/components/ui/button';
	import { formatCount } from '$lib/utilities/numbers';
	import { vulnTemplatesApi } from '$lib/api/vulnerabilities';
	import { auth } from '$lib/stores/auth.svelte';
	import type { DashboardReadiness } from '$lib/types/dashboard';

	interface Props {
		readiness: DashboardReadiness | null;
		failed?: boolean;
	}

	let { readiness, failed = false }: Props = $props();
	let syncing = $state(false);
	let downloading = $state(false);

	const isAdmin = $derived(auth.user?.is_superuser ?? false);

	let checksReady = $derived(!!readiness?.checks_ready);
	let workerReady = $derived(!!readiness?.worker_online);

	let concurrency = $derived(
		readiness?.worker_concurrency ? `${readiness.worker_concurrency} concurrent stages` : ''
	);

	async function sync() {
		syncing = true;
		try {
			const result = await vulnTemplatesApi.sync();
			downloading = result.started;
			if (result.started) toast.success('Library sync started', { description: result.message });
			else toast.error(result.message);
		} catch {
			toast.error('Library sync not started');
		} finally {
			syncing = false;
		}
	}
</script>

{#if !readiness}
	<div class="srow" role="status">
		<i class="statusdot" style:color={failed ? 'var(--hi)' : 'var(--mut)'}></i>
		<div>
			<strong>{failed ? 'Readiness unavailable' : 'Checking system readiness'}</strong>
			{#if failed}<p>Refresh to try again. Your inventory is still available.</p>{/if}
		</div>
	</div>
{:else}
	<div class="srow">
		<i class="statusdot" style:color={workerReady ? 'var(--mint)' : 'var(--hi)'}></i>
		<div>
			<strong>{workerReady ? 'Worker online' : 'Worker offline'}</strong>
			<p>
				{workerReady
					? concurrency || 'The worker is connected.'
					: 'You can save targets now. Assessments need an available worker.'}
			</p>
		</div>
	</div>
	<div class="srow">
		<i class="statusdot" style:color={checksReady ? 'var(--mint)' : 'var(--hi)'}></i>
		<div>
			<strong
				>{checksReady
					? 'Checks indexed'
					: downloading
						? 'Library sync requested'
						: 'Checks pending'}</strong
			>
			<p>
				{checksReady
					? formatCount(readiness.checks_total) + ' vulnerability checks available.'
					: 'The vulnerability check library has not been indexed.'}
			</p>
		</div>
		{#if !checksReady && isAdmin && !downloading}
			<Button variant="link" size="sm" class="link sync" disabled={syncing} onclick={sync}
				><RefreshCw class="i sm" />{syncing ? 'Starting' : 'Sync library'}</Button
			>
		{/if}
	</div>
{/if}
