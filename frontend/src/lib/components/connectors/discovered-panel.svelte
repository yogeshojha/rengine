<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import CompassIcon from '@lucide/svelte/icons/compass';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import ListHeader from '$lib/components/scans/results/table/list-header.svelte';
	import DomainRow from './domain-row.svelte';
	import { DOMAIN_COLUMNS, DOMAIN_LEAD_COLUMNS, DOMAIN_REASON_COLUMN } from './columns';
	import { connectorsApi } from '$lib/api/connectors';
	import { connectors } from '$lib/stores/connectors.svelte';
	import { targetsStore } from '$lib/stores/targets.svelte';
	import type { Connector, TargetAdded } from '$lib/types/connector';

	let { connector, projectId }: { connector: Connector; projectId: string } = $props();

	type Pending = { domain: string; action: 'add' | 'dismiss' };

	let working = $state<Pending | null>(null);
	let added = $state<Map<string, TargetAdded>>(new Map());
	let pending = $state<Pending | null>(null);
	let loadedFor = $state<string | null>(null);

	const connectorId = $derived(connector.id);
	const rows = $derived(connectors.discovered);
	const mixed = $derived(new Set(rows.map((row) => row.reason)).size > 1);
	const columns = $derived(mixed ? [DOMAIN_REASON_COLUMN, ...DOMAIN_COLUMNS] : DOMAIN_COLUMNS);

	$effect(() => {
		const id = connectorId;
		untrack(() => {
			void connectors.loadDiscovered(id, projectId).then(() => (loadedFor = id));
		});
	});

	async function reload() {
		await connectors.loadDiscovered(connector.id, projectId);
		await connectors.load(projectId, true);
	}

	function retry() {
		const id = connectorId;
		loadedFor = null;
		void connectors.loadDiscovered(id, projectId).then(() => (loadedFor = id));
	}

	async function add(domain: string) {
		working = { domain, action: 'add' };
		try {
			const result = await connectorsApi.addTarget(connector.id, projectId, domain);
			added = new Map([...added, [domain, result]]);
			pending = null;
			await reload();
			const slug = targetsStore.filters?.projectSlug;
			if (slug) void targetsStore.fetchAll(slug, 1, true);
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Target not added');
		} finally {
			working = null;
		}
	}

	function confirm() {
		if (!pending) return;
		const { domain, action } = pending;
		if (action === 'dismiss') void dismiss(domain);
		else void add(domain);
	}

	async function dismiss(domain: string) {
		working = { domain, action: 'dismiss' };
		try {
			await connectorsApi.dismissDomain(connector.id, projectId, domain);
			pending = null;
			await reload();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Domain not dismissed');
		} finally {
			working = null;
		}
	}
</script>

{#if rows.length === 0 && loadedFor !== connectorId}
	<div class="flex flex-col gap-2 p-4">
		{#each Array(4) as _, i (i)}
			<Skeleton class="h-16 w-full" />
		{/each}
	</div>
{:else if connectors.discoveredError && rows.length === 0}
	<EmptyState
		bare
		icon={TriangleAlertIcon}
		title="Domains not loaded"
		description={connectors.discoveredError}
	>
		<Button variant="outline" size="sm" onclick={retry}>Retry</Button>
	</EmptyState>
{:else if rows.length === 0}
	<EmptyState bare icon={CompassIcon} title="No new domains" />
{:else}
	<ScrollArea orientation="horizontal">
		<div role="table" aria-label="New domains">
			<ListHeader lead={DOMAIN_LEAD_COLUMNS} {columns} sortKey="" sortDir={1} onSort={() => {}} />
			{#each rows as row (row.domain)}
				<DomainRow
					{row}
					{columns}
					added={added.get(row.domain) ?? null}
					busy={working?.domain === row.domain}
					adding={working?.domain === row.domain && working.action === 'add'}
					canDismiss={may(Feature.TRIAGE)}
					canAdd={may(Feature.TARGETS)}
					onDismiss={() => (pending = { domain: row.domain, action: 'dismiss' })}
					onAdd={() => (pending = { domain: row.domain, action: 'add' })}
				/>
			{/each}
		</div>
	</ScrollArea>
{/if}

<ConfirmDialog
	open={pending !== null}
	title={pending
		? pending.action === 'dismiss'
			? `Dismiss ${pending.domain}`
			: `Add ${pending.domain} as a target`
		: ''}
	confirmLabel={pending?.action === 'dismiss' ? 'Dismiss' : 'Add target'}
	loadingLabel={pending?.action === 'dismiss' ? 'Dismissing' : 'Adding'}
	loading={working !== null}
	onOpenChange={(v) => {
		if (!v) pending = null;
	}}
	onConfirm={confirm}
/>
