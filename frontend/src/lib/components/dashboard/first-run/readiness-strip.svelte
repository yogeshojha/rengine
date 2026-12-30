<script lang="ts">
	import { toast } from 'svelte-sonner';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/utilities/strings';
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
		</div>
	</div>
{:else}
	<div class="srow">
		<i class="statusdot" style:color={workerReady ? 'var(--mint)' : 'var(--hi)'}></i>
		<div>
			<strong>{workerReady ? 'Worker online' : 'Worker offline'}</strong>
			{#if workerReady && concurrency}<p>{concurrency}</p>{/if}
		</div>
	</div>
	<div class="srow">
		<i class="statusdot" style:color={checksReady ? 'var(--mint)' : 'var(--hi)'}></i>
		<div>
			<strong
				>{checksReady
					? 'Templates indexed'
					: downloading
						? 'Library sync requested'
						: 'No templates indexed'}</strong
			>
			{#if checksReady}
				<p>{plural(readiness.checks_total, 'Nuclei template')} in the library.</p>
			{/if}
		</div>
		{#if !checksReady && isAdmin && !downloading}
			<Button variant="link" size="sm" class="link sync" disabled={syncing} onclick={sync}
				><RefreshCw class="i sm" />{syncing ? 'Starting' : 'Sync library'}</Button
			>
		{/if}
	</div>
{/if}
