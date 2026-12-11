<script lang="ts">
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import { ROUTES } from '$lib/config/routes';
	import { rechecks } from '$lib/stores/rechecks.svelte';
	import type { Recheck } from '$lib/types/recheck';
	import { relativeTime } from '$lib/utilities/dates';
	import {
		isRecheckLive,
		realChanges,
		recheckFailed,
		recheckPaused
	} from '$lib/utilities/rechecks';
	import { formatSeconds } from '$lib/utilities/format';
	import { plural } from '$lib/utilities/strings';
	import OutcomeMark, { type Outcome } from '$lib/components/outcome-mark.svelte';

	interface Props {
		scanId: string;
		assetKey: string;
	}

	let { scanId, assetKey }: Props = $props();

	let entries = $derived(rechecks.history(scanId, assetKey));

	const mark = (r: Recheck): Outcome =>
		isRecheckLive(r)
			? 'live'
			: recheckFailed(r)
				? 'failed'
				: !recheckPaused(r) && r.changed
					? 'info'
					: 'quiet';
</script>

{#if entries.length}
	<div class="flex flex-col">
		{#each entries as entry (entry.scan_id + entry.asset_key)}
			<div class="border-b px-1 py-3 last:border-b-0">
				<div class="flex flex-wrap items-start gap-x-2 gap-y-1 text-sm leading-5">
					<OutcomeMark outcome={mark(entry)} />
					<span class="font-medium">
						{isRecheckLive(entry) ? 'Rechecking now' : relativeTime(entry.created_at)}
					</span>
					{#if isRecheckLive(entry)}
						<span class="flex h-5 items-center">
							<RefreshCw class="size-3 animate-spin text-primary" />
						</span>
					{:else if recheckFailed(entry)}
						<span class="text-destructive">Recheck failed</span>
					{:else if recheckPaused(entry)}
						<span class="text-muted-foreground">Paused</span>
					{:else if entry.changed}
						<span>{plural(realChanges(entry).length, 'change')}</span>
					{:else}
						<span class="text-muted-foreground">No change</span>
					{/if}
					<span class="ml-auto text-xs leading-5 text-muted-foreground">
						{entry.stage_titles.join(' · ')}{entry.duration_seconds != null
							? ` · ${formatSeconds(entry.duration_seconds)}`
							: ''}
					</span>
				</div>

				{#if entry.changes.length}
					<dl class="mt-2 grid grid-cols-[6rem_minmax(0,1fr)] gap-x-3 gap-y-1 pl-5">
						{#each entry.changes as change (change.field)}
							<dt class="text-xs text-muted-foreground">{change.label}</dt>
							<dd class="font-mono text-xs break-all">
								{#if change.before && change.after}
									<span class="text-muted-foreground line-through">{change.before}</span>
									<span class="px-1 text-muted-foreground">→</span>
									<span class="font-medium">{change.after}</span>
								{:else if change.after}
									<span class="font-medium">{change.after}</span>
								{:else}
									<span class="text-muted-foreground">gone</span>
								{/if}
							</dd>
						{/each}
					</dl>
				{/if}

				{#if !isRecheckLive(entry)}
					<a
						href={ROUTES.scan(entry.scan_id)}
						class="hit-24 mt-2 ml-5 inline-flex items-center gap-1 text-xs font-medium text-primary hover:text-primary/80"
					>
						Open focused scan <ArrowUpRight class="size-3" />
					</a>
				{/if}
			</div>
		{/each}
	</div>
{/if}
