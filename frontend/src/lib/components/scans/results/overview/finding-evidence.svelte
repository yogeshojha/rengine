<script lang="ts">
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import * as Card from '$lib/components/ui/card';
	import { EVIDENCE_ORDER, evidenceLabel, evidenceToken } from '$lib/config/evidence';
	import { SEVERITY_ORDER, SEVERITY_CHIP, severityLabel } from '$lib/config/vulnerabilities';
	import { TIER_ACT_EPSS } from '$lib/config/dashboard';
	import { formatCount } from '$lib/utilities/numbers';
	import type { ReviewRow } from './review';

	let {
		rows,
		filter,
		inspect
	}: {
		rows: ReviewRow[];
		filter: (q: string) => void;
		inspect: (row: ReviewRow, list: ReviewRow[]) => void;
	} = $props();
	let severities = $derived(
		SEVERITY_ORDER.filter((s) => rows.some((r) => r.finding.severity === s))
	);
	let matrix = $derived(
		[...EVIDENCE_ORDER].reverse().map((e) => {
			const matches = rows.filter((r) => r.finding.evidence === e);
			return {
				e,
				counts: severities.map((s) => matches.filter((r) => r.finding.severity === s).length)
			};
		})
	);
	let tracked = $derived(rows.filter((r) => r.finding.tickets?.some((t) => t.external_key)));
	let signals = $derived([
		{ label: 'Listed in KEV', count: rows.filter((r) => r.finding.is_kev).length, query: 'is:kev' },
		{
			label: 'EPSS ≥ ' + Number((100 * TIER_ACT_EPSS).toFixed(2)) + '%',
			count: rows.filter(
				(r) => r.finding.epss_score != null && r.finding.epss_score >= TIER_ACT_EPSS
			).length,
			query: 'epss:>=' + TIER_ACT_EPSS
		},
		{ label: 'Linked to tickets', count: tracked.length, query: '' }
	]);
</script>

<div class="grid gap-4 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
	<Card.Root class="min-w-0 gap-3 p-4">
		<h3 class="font-semibold">Evidence by severity</h3>
		<div class="overflow-x-auto">
			<table class="w-full text-center text-xs tabular-nums">
				<thead class="text-muted-foreground"
					><tr
						><th class="pb-2 text-left font-medium">Confidence</th>
						{#each severities as s (s)}<th class="px-1 pb-2 font-medium">{severityLabel(s)}</th
							>{/each}
					</tr></thead
				>
				<tbody>
					{#each matrix as line (line.e)}
						<tr class="border-t"
							><th class="py-2 pr-3 text-left font-medium whitespace-nowrap"
								>{evidenceLabel(line.e)}</th
							>
							{#each severities as s, i (s)}
								<td class="p-1">
									{#if line.counts[i]}
										<button
											class="w-full min-w-10 rounded-md px-2 py-1 font-semibold hover:underline {SEVERITY_CHIP[
												s
											].chip}"
											aria-label={line.counts[i] + ' ' + s + ' findings, ' + evidenceLabel(line.e)}
											onclick={() => filter(evidenceToken(line.e) + ' and severity:' + s)}
											>{formatCount(line.counts[i])}</button
										>
									{:else}<span class="text-muted-foreground">—</span>{/if}
								</td>
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	</Card.Root>
	<Card.Root class="min-w-0 gap-2 p-4">
		<h3 class="font-semibold">Threat signals and tickets</h3>
		<p class="text-xs text-muted-foreground">Findings can match more than one signal.</p>
		<div>
			{#each signals as signal (signal.label)}
				<button
					class="flex w-full items-center gap-3 border-t py-3 text-sm enabled:hover:text-primary"
					disabled={!signal.count}
					onclick={() => (signal.query ? filter(signal.query) : inspect(tracked[0], tracked))}
				>
					{signal.label}<span class="ml-auto font-medium tabular-nums"
						>{formatCount(signal.count)}</span
					><ChevronRight class="size-3.5 text-muted-foreground" />
				</button>
			{/each}
		</div>
	</Card.Root>
</div>
