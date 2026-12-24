<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import * as Card from '$lib/components/ui/card';
	import * as Tooltip from '$lib/components/ui/tooltip';
	import ResultsPagination from '../table/results-pagination.svelte';
	import { Input } from '$lib/components/ui/input';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import Hint from '$lib/components/hint.svelte';
	import PanelHead from '$lib/components/panel-head.svelte';
	import Fingerprint from '@lucide/svelte/icons/fingerprint';
	import {
		CHECK_BY_KEY,
		FACT_CHIP,
		isSpoofable,
		postureQuery,
		sortChecks,
		zoneFacts
	} from '$lib/config/domain-posture';
	import { TONE_DOT } from '$lib/config/hygiene';
	import type { DomainPostureSummary } from '$lib/types/domain-posture';
	import { plural } from '$lib/utilities/strings';

	interface Props {
		summary: DomainPostureSummary | null;
		loading: boolean;
		onFilter: (search: string) => void;
	}

	let { summary, loading, onFilter }: Props = $props();

	const ZONE_PAGE_SIZE = 8;
	let page = $state(0);
	let search = $state('');

	let zones = $derived(summary?.zones ?? []);
	let hasData = $derived((summary?.evaluated ?? 0) > 0);
	let term = $derived(search.trim().toLowerCase());
	let matching = $derived(term ? zones.filter((z) => z.zone.toLowerCase().includes(term)) : zones);
	let current = $derived(
		Math.min(page, Math.max(0, Math.ceil(matching.length / ZONE_PAGE_SIZE) - 1))
	);
	let start = $derived(current * ZONE_PAGE_SIZE);
</script>

{#if (loading && !summary) || hasData}
	<Card.Root class="gap-0 overflow-hidden py-0">
		<PanelHead
			title="Domain posture"
			description="SPF, DMARC, DKIM, MTA-STS, DNSSEC and CAA per zone"
		>
			{#if summary}
				<span class="tabular-nums">{plural(summary.zone_count, 'zone', 'zones')}</span>
				{#if summary.mail_hosts > 0}
					<span class="tabular-nums">{plural(summary.mail_hosts, 'mail host', 'mail hosts')}</span>
				{/if}
				{#if summary.warning > 0}
					<span class="flex items-center gap-1.5 tabular-nums">
						<span class="size-1.5 rounded-full {TONE_DOT.warning}" aria-hidden="true"></span>
						{formatCount(summary.warning)} warning
					</span>
				{/if}
				{#if summary.info > 0}
					<span class="flex items-center gap-1.5 tabular-nums">
						<span class="size-1.5 rounded-full {TONE_DOT.info}" aria-hidden="true"></span>
						{formatCount(summary.info)} info
					</span>
				{/if}
				{#if summary.spoofable > 0}
					<span class="tabular-nums">{formatCount(summary.spoofable)} spoofable</span>
				{/if}
			{/if}
		</PanelHead>

		{#if !summary}
			<div class="flex flex-col gap-3 p-5">
				{#each Array(3) as _, i (i)}
					<Skeleton class="h-12 w-full" />
				{/each}
			</div>
		{:else}
			{#if zones.length > ZONE_PAGE_SIZE}
				<div class="border-b px-5 py-3">
					<Input
						type="search"
						placeholder="Filter zones"
						aria-label="Filter zones"
						class="h-8 max-w-sm"
						bind:value={search}
						oninput={() => (page = 0)}
					/>
				</div>
			{/if}
			{#key current}
				<ScrollArea class={matching.length > ZONE_PAGE_SIZE ? 'h-96' : ''}>
					<ul class="flex flex-col divide-y">
						{#each matching.slice(start, start + ZONE_PAGE_SIZE) as z (z.zone)}
							{@const issues = sortChecks(z.posture_issues)}
							{@const facts = zoneFacts(z)}
							<li class="flex flex-col gap-2 px-5 py-3">
								<div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
									<span class="font-mono text-sm wrap-anywhere">{z.zone}</span>
									{#if z.parent}
										<span class="text-xs text-muted-foreground">mail host under {z.parent}</span>
									{/if}
									<span class="text-xs text-muted-foreground tabular-nums">
										{plural(z.hosts, 'web asset', 'web assets')}
									</span>
									{#if isSpoofable(issues)}
										<span class="text-xs text-warning">Spoofable</span>
									{/if}
								</div>
								<div class="flex flex-wrap gap-1">
									{#each facts as f (f.key)}
										<Hint text={f.hint}>
											{#snippet child(props)}
												<span
													{...props}
													class="inline-flex h-5 items-center gap-1 rounded-sm border px-1.5 text-2xs {FACT_CHIP[
														f.tone
													]}"
												>
													<span class="opacity-70">{f.label}</span>
													<span class="font-mono">{f.value}</span>
												</span>
											{/snippet}
										</Hint>
									{/each}
								</div>
								{#if issues.length}
									<ul class="flex flex-wrap gap-1">
										{#each issues as key (key)}
											{@const spec = CHECK_BY_KEY[key]}
											<li>
												<Tooltip.Root>
													<Tooltip.Trigger>
														{#snippet child({ props })}
															<button
																{...props}
																type="button"
																class="inline-flex h-6 items-center gap-1.5 rounded-md border border-border px-2 text-xs transition-colors hover:bg-muted/50"
																onclick={() => onFilter(postureQuery(key))}
															>
																<span
																	class="size-1.5 rounded-full {spec
																		? TONE_DOT[spec.tone]
																		: 'bg-muted'}"
																	aria-hidden="true"
																></span>
																{spec?.label ?? key}
															</button>
														{/snippet}
													</Tooltip.Trigger>
													<Tooltip.Content class="flex max-w-xs items-center gap-1.5">
														{z.evidence[key] ?? spec?.help ?? key}
														<Fingerprint class="size-3 opacity-60" />
														<span class="font-mono">{postureQuery(key)}</span>
													</Tooltip.Content>
												</Tooltip.Root>
											</li>
										{/each}
									</ul>
								{:else}
									<span class="text-xs text-muted-foreground">Passes every applicable check</span>
								{/if}
							</li>
						{:else}<li class="px-5 py-4 text-sm text-muted-foreground">No matching zones</li>
						{/each}
					</ul>
				</ScrollArea>
			{/key}
			{#if matching.length > ZONE_PAGE_SIZE}
				<ResultsPagination
					noun="zone"
					page={current}
					pageSize={ZONE_PAGE_SIZE}
					total={matching.length}
					onPage={(n) => (page = n)}
				/>
			{/if}
		{/if}
	</Card.Root>
{/if}
