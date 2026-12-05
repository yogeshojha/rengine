<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { TargetType, bgpApplies, type BgpSummaryData } from '$lib/types/target';
	import { TaskStatus } from '$lib/types/task-status';
	import { formatShortDate } from '$lib/utilities/dates';
	import * as HoverCard from '$lib/components/ui/hover-card';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Radio from '@lucide/svelte/icons/radio';
	import RadioTower from '@lucide/svelte/icons/radio-tower';
	import Clock from '@lucide/svelte/icons/clock';
	import Network from '@lucide/svelte/icons/network';
	import Server from '@lucide/svelte/icons/server';
	import Users from '@lucide/svelte/icons/users';
	import CircleDot from '@lucide/svelte/icons/circle-dot';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import CircleX from '@lucide/svelte/icons/circle-x';

	interface Props {
		status: string;
		bgp: BgpSummaryData | null;
		targetType: TargetType;
		targetValue: string;
		onClick?: () => void;
	}

	let { status, bgp, targetType, targetValue, onClick }: Props = $props();

	let isApplicable = $derived(bgpApplies(targetType));

	let inlineSummary = $derived.by(() => {
		if (!bgp) return '';

		switch (targetType) {
			case TargetType.ASN: {
				if (bgp.announced === false) return 'Not announced';
				const parts: string[] = [];
				if (bgp.prefix_count != null) {
					parts.push(`${bgp.prefix_count} ${bgp.prefix_count === 1 ? 'prefix' : 'prefixes'}`);
				}
				if (bgp.peer_count != null) {
					parts.push(`${bgp.peer_count} ${bgp.peer_count === 1 ? 'peer' : 'peers'}`);
				}
				return parts.join(' · ') || 'Announced';
			}
			case TargetType.IP:
			case TargetType.IP_RANGE: {
				const parts: string[] = [];
				if (bgp.asn != null) parts.push(`AS${bgp.asn}`);
				if (bgp.holder) parts.push(bgp.holder);
				return parts.join('  ·  ');
			}
			default:
				return '';
		}
	});

	let isNotAnnounced = $derived(targetType === TargetType.ASN && bgp?.announced === false);

	function formatNumber(n: number | null | undefined): string {
		if (n == null) return '—';
		return formatCount(n);
	}

	function handleClick(e: MouseEvent) {
		e.stopPropagation();
		onClick?.();
	}
</script>

{#if isApplicable && (status === TaskStatus.PENDING || status === TaskStatus.QUERYING)}
	<div class="flex h-4 items-center gap-1.5" aria-busy="true">
		<Skeleton class="size-3 shrink-0 rounded-full" />
		<Skeleton class="h-3 w-28" />
	</div>
{:else if isApplicable && status === TaskStatus.FAILED}
	<div class="flex items-center gap-1.5 text-xs text-destructive">
		<TriangleAlert class="h-3 w-3" />
		<span>BGP failed</span>
	</div>
{:else if isApplicable && status === TaskStatus.SUCCESS && bgp && inlineSummary}
	<HoverCard.Root openDelay={250} closeDelay={100}>
		<HoverCard.Trigger>
			{#snippet child({ props })}
				<button
					{...props}
					type="button"
					class="flex items-center gap-1.5 text-xs transition-colors cursor-pointer max-w-full
						{isNotAnnounced ? 'text-warning' : 'text-muted-foreground hover:text-foreground'}"
					onclick={handleClick}
				>
					{#if targetType === TargetType.ASN}
						<RadioTower class="h-3 w-3 shrink-0" />
					{:else}
						<Radio class="h-3 w-3 shrink-0" />
					{/if}
					<span class="truncate font-mono">{inlineSummary}</span>
					{#if isNotAnnounced}
						<span class="inline-block h-1.5 w-1.5 rounded-full shrink-0 bg-warning"></span>
					{/if}
				</button>
			{/snippet}
		</HoverCard.Trigger>
		<HoverCard.Content class="w-80 p-0" align="start" side="bottom">
			{#if targetType === TargetType.ASN}
				<div class="px-4 pt-3.5 pb-3 border-b border-border/50">
					<div class="flex items-center gap-2">
						<div class="flex items-center justify-center h-8 w-8 rounded-lg bg-muted">
							<RadioTower class="h-4 w-4 text-muted-foreground" />
						</div>
						<div class="min-w-0 flex-1">
							<p class="text-sm font-medium font-mono">{targetValue}</p>
							<p class="text-xs text-muted-foreground">BGP</p>
						</div>
					</div>
				</div>

				<div class="px-4 py-3 space-y-3">
					<div class="flex items-start gap-2.5">
						{#if bgp.announced === false}
							<span class="flex h-4 shrink-0 items-center">
								<CircleX class="h-3.5 w-3.5 text-warning" />
							</span>
						{:else}
							<span class="flex h-4 shrink-0 items-center">
								<CircleCheck class="h-3.5 w-3.5 text-foreground" />
							</span>
						{/if}
						<div>
							<p class="text-2xs text-muted-foreground uppercase tracking-wide leading-4 mb-0.5">
								Status
							</p>
							<p
								class="text-sm font-medium {bgp.announced === false
									? 'text-warning'
									: 'text-foreground'}"
							>
								{bgp.announced === false ? 'Not announced' : 'Announced'}
							</p>
						</div>
					</div>

					{#if bgp.announced !== false}
						<div class="flex items-start gap-2.5">
							<span class="flex h-4 shrink-0 items-center">
								<Network class="h-3.5 w-3.5 text-muted-foreground" />
							</span>
							<div>
								<p class="text-2xs text-muted-foreground uppercase tracking-wide leading-4 mb-0.5">
									Announced prefixes
								</p>
								<p class="text-sm font-medium tabular-nums">{formatNumber(bgp.prefix_count)}</p>
							</div>
						</div>

						<div class="flex items-start gap-2.5">
							<span class="flex h-4 shrink-0 items-center">
								<Users class="h-3.5 w-3.5 text-muted-foreground" />
							</span>
							<div>
								<p class="text-2xs text-muted-foreground uppercase tracking-wide leading-4 mb-0.5">
									Peers
								</p>
								<p class="text-sm font-medium tabular-nums">{formatNumber(bgp.peer_count)}</p>
							</div>
						</div>
					{/if}
				</div>
			{:else}
				<div class="px-4 pt-3.5 pb-3 border-b border-border/50">
					<div class="flex items-center gap-2">
						<div class="flex items-center justify-center h-8 w-8 rounded-lg bg-muted">
							<Radio class="h-4 w-4 text-muted-foreground" />
						</div>
						<div class="min-w-0 flex-1">
							<p class="text-sm font-medium font-mono">{targetValue}</p>
							<p class="text-xs text-muted-foreground">Routing</p>
						</div>
					</div>
				</div>

				<div class="px-4 py-3 space-y-3">
					{#if bgp.asn != null}
						<div class="flex items-start gap-2.5">
							<span class="flex h-4 shrink-0 items-center">
								<Server class="h-3.5 w-3.5 text-muted-foreground" />
							</span>
							<div>
								<p class="text-2xs text-muted-foreground uppercase tracking-wide leading-4 mb-0.5">
									Announcing ASN
								</p>
								<p class="text-sm font-medium font-mono">AS{bgp.asn}</p>
							</div>
						</div>
					{/if}

					{#if bgp.holder}
						<div class="flex items-start gap-2.5">
							<span class="flex h-4 shrink-0 items-center">
								<CircleDot class="h-3.5 w-3.5 text-muted-foreground" />
							</span>
							<div>
								<p class="text-2xs text-muted-foreground uppercase tracking-wide leading-4 mb-0.5">
									Holder
								</p>
								<p class="text-sm">{bgp.holder}</p>
							</div>
						</div>
					{/if}

					{#if bgp.prefix}
						<div class="flex items-start gap-2.5">
							<span class="flex h-4 shrink-0 items-center">
								<Network class="h-3.5 w-3.5 text-muted-foreground" />
							</span>
							<div>
								<p class="text-2xs text-muted-foreground uppercase tracking-wide leading-4 mb-0.5">
									Containing prefix
								</p>
								<p class="text-sm font-mono">{bgp.prefix}</p>
							</div>
						</div>
					{/if}
				</div>
			{/if}

			<div class="px-4 py-2.5 border-t border-border/50 bg-muted/30">
				<div class="flex items-center justify-between">
					{#if bgp.queried_at}
						<div class="flex items-center gap-1.5 text-2xs text-muted-foreground">
							<Clock class="h-3 w-3" />
							<span>Queried {formatShortDate(bgp.queried_at)}</span>
						</div>
					{/if}
					<button
						type="button"
						class="ml-auto flex items-center gap-1 text-2xs text-primary/70 transition-colors hover:text-primary"
						onclick={handleClick}
					>
						Details
					</button>
				</div>
			</div>
		</HoverCard.Content>
	</HoverCard.Root>
{/if}
