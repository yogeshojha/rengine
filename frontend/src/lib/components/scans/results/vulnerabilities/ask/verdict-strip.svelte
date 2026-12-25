<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import ScanLine from '@lucide/svelte/icons/scan-line';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { FactTone } from '$lib/config/ask';
	import type { AskBrief, AskSubject } from '$lib/types/ask';
	import EvidencePeek from './evidence-peek.svelte';
	import { panelSummary } from './panel-summary';

	interface Props {
		subject: AskSubject;
		brief: AskBrief | null;
		loading: boolean;
		compact: boolean;
		onOpenEvidence?: () => void;
	}

	let { brief, subject, loading, compact, onOpenEvidence }: Props = $props();
	let summary = $derived(brief && panelSummary(brief, subject));
</script>

{#if loading && !brief}
	<Skeleton class={compact ? 'h-9' : 'h-32 rounded-xl'} />
{:else if brief && summary}
	<div
		class="min-w-0 rounded-xl border bg-muted/35 px-4"
		class:py-4={!compact}
		class:py-2={compact}
	>
		{#if !compact}
			<div
				class="flex items-center gap-1.5 text-xs font-semibold"
				class:text-warning={summary.warning}
				class:text-primary={!summary.warning}
			>
				{#if summary.warning}<TriangleAlert class="size-3.5" />{:else}<ScanLine
						class="size-3.5"
					/>{/if}
				{summary.label}
			</div>
			<h3 class="mt-1.5 text-base font-semibold tracking-tight wrap-anywhere">
				{summary.headline}
			</h3>
			{#if summary.detail}
				<p class="mt-1 text-sm leading-relaxed wrap-anywhere text-muted-foreground">
					{summary.detail}
				</p>
			{/if}
		{/if}
		{#if brief.facts.length}
			<details
				class="group/facts"
				class:mt-3={!compact}
				class:border-t={!compact}
				class:pt-3={!compact}
			>
				<summary
					class="flex cursor-pointer list-none items-center justify-between gap-2 rounded text-xs font-medium text-primary hover:underline"
				>
					<span
						>{compact ? summary.label : 'View evidence'} · {brief.facts.length}
						{brief.facts.length === 1 ? 'fact' : 'facts'}</span
					>
					<ChevronDown class="size-4 shrink-0 group-open/facts:rotate-180" />
				</summary>
				<ol class="mt-2 flex flex-col divide-y">
					{#each brief.facts as fact (fact.n)}
						<li class="flex min-w-0 gap-2.5 py-2.5 last:pb-0">
							<span
								class="grid size-5 shrink-0 place-items-center rounded-md bg-muted font-mono text-xs"
								class:text-primary={fact.tone === FactTone.FOR}
								class:text-warning={fact.tone === FactTone.AGAINST}>{fact.n}</span
							>
							<div class="min-w-0 flex-1 space-y-1 wrap-anywhere">
								<div class="text-sm font-medium">{fact.label}</div>
								{#if fact.detail}
									<p class="text-xs leading-relaxed text-muted-foreground">{fact.detail}</p>
								{/if}
								{#if fact.field && fact.lines.length}
									<EvidencePeek
										field={fact.field}
										lines={fact.lines}
										text={fact.field === 'request'
											? (subject.request ?? null)
											: (subject.response ?? null)}
										mark={fact.n}
										onOpen={onOpenEvidence}
										capped
									/>
								{/if}
							</div>
						</li>
					{/each}
				</ol>
			</details>
		{:else if compact}
			<p class="text-xs text-muted-foreground">No stored facts</p>
		{/if}
	</div>
{/if}
