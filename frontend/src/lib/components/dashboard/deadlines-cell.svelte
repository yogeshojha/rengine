<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';
	import { safeHref } from '$lib/utilities/links';
	import { ROUTES } from '$lib/config/routes';
	import { EXPIRING_DAYS } from '$lib/config/dashboard';
	import type { DashboardOverview } from '$lib/types/dashboard';
	import { formatDateTime, formatDay, MS_PER_DAY, EXPIRY_WARN_DAYS } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import type { WidgetHeading } from './overview/report';

	let {
		overview,
		big,
		heading,
		maximize
	}: { overview: DashboardOverview; big: boolean; heading: WidgetHeading; maximize: () => void } =
		$props();
	let total = $derived(overview.expiring_total + overview.certs.deadlines_total);
	let entries = $derived.by(() => {
		const now = Date.parse(overview.generated_at);
		const rows = [
			...overview.expiring.map((t) => ({
				key: t.target_id,
				name: t.target_value,
				kind: 'Domain',
				at: t.expires_at,
				href: ROUTES.target(t.target_id, 'whois')
			})),
			...overview.certs.deadlines.map((t) => ({
				key: t.target_id + ':' + t.name,
				name: t.name,
				kind: 'TLS',
				at: t.expires_at,
				href: ROUTES.target(t.target_id, 'web-assets')
			}))
		];
		return rows
			.sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
			.map((row) => {
				const diff = Date.parse(row.at) - now;
				const days = Math.floor(Date.parse(row.at) / MS_PER_DAY) - Math.floor(now / MS_PER_DAY);
				const tone = diff <= 0 ? 'bad' : days <= EXPIRY_WARN_DAYS ? 'warn' : undefined;
				return {
					...row,
					tone,
					when:
						diff <= 0
							? 'Expired'
							: days === 0
								? 'Today'
								: days === 1
									? 'Tomorrow'
									: formatDay(row.at.slice(0, 10))
				} as const;
			});
	});
	let expired = $derived(entries.filter((e) => e.tone === 'bad').length);
</script>

{@render heading('Expired or due within ' + EXPIRING_DAYS + ' days · UTC')}
{#each entries.slice(0, big ? entries.length : 5) as row (row.key)}
	<Hint text={row.name + ' · ' + formatDateTime(row.at)}
		>{#snippet child(props)}<a {...props} class="detailRow expiryRow" href={safeHref(row.href)}>
				<span class="mono">{row.name}</span>
				<span class="badge" class:sky={row.kind === 'TLS'} class:mint={row.kind === 'Domain'}
					>{row.kind}</span
				>
				<time class:crit={row.tone === 'bad'} class:hi={row.tone === 'warn'} datetime={row.at}
					>{big ? formatDateTime(row.at) : row.when}</time
				>
				<ArrowRight class="i sm" />
			</a>{/snippet}</Hint
	>
{:else}<div class="empty">No upcoming expirations</div>{/each}
<div class="foot between">
	<span>{plural(total, 'deadline')} · {expired}{entries.length < total ? '+' : ''} expired</span>
	{#if big || !entries.length}<span>{entries.length} of {total} shown</span>
	{:else}<Button variant="link" size="sm" class="link" onclick={maximize}
			>View {total > entries.length ? entries.length : 'all ' + total} <ArrowRight /></Button
		>{/if}
</div>
