<script lang="ts">
	import type { WhoisRecordRead } from '$lib/types/whois';
	import {
		formatShortDate,
		getExpirationUrgency,
		formatExpirationLabel,
		getDomainAge,
		type ExpirationUrgency
	} from '$lib/utilities/dates';
	import * as Alert from '$lib/components/ui/alert';
	import Hint from '$lib/components/hint.svelte';
	import { Badge } from '$lib/components/ui/badge';
	import { Separator } from '$lib/components/ui/separator';
	import EmptyState from '$lib/components/empty-state.svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import Server from '@lucide/svelte/icons/server';
	import Network from '@lucide/svelte/icons/network';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import ShieldX from '@lucide/svelte/icons/shield-x';
	import Building from '@lucide/svelte/icons/building';
	import UserRound from '@lucide/svelte/icons/user-round';
	import Mail from '@lucide/svelte/icons/mail';
	import Hash from '@lucide/svelte/icons/hash';
	import MonitorCog from '@lucide/svelte/icons/monitor-cog';
	import Flag from '@lucide/svelte/icons/flag';
	import Cable from '@lucide/svelte/icons/cable';
	import CalendarDays from '@lucide/svelte/icons/calendar-days';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import CalendarCheck from '@lucide/svelte/icons/calendar-check';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import OctagonAlert from '@lucide/svelte/icons/octagon-alert';
	import ExternalLink from '@lucide/svelte/icons/external-link';

	interface Props {
		record: WhoisRecordRead;
		onCorrelationClick?: (type: string, value: string) => void;
	}

	let { record, onCorrelationClick }: Props = $props();

	let urgency = $derived<ExpirationUrgency>(
		record.expiration_date ? getExpirationUrgency(record.expiration_date) : 'none'
	);

	let expirationLabel = $derived(
		record.expiration_date ? formatExpirationLabel(record.expiration_date) : ''
	);

	let domainAge = $derived(record.registration_date ? getDomainAge(record.registration_date) : '');

	let showAlert = $derived(
		urgency === 'expired' || urgency === 'critical' || urgency === 'warning'
	);

	let alertMessage = $derived(showAlert ? `${expirationLabel}.` : '');

	let hasNameservers = $derived(record.nameservers && record.nameservers.length > 0);

	let hasStatuses = $derived(record.domain_status && record.domain_status.length > 0);

	let hasDnssec = $derived(record.dnssec != null);

	let hasFields = $derived(
		!!(
			record.registrant_name ||
			record.registrar_name ||
			record.network_cidr ||
			record.country ||
			record.registration_date ||
			record.last_changed_date ||
			record.expiration_date ||
			record.whois_server ||
			record.rir
		) ||
			(record.asn_range_start != null && record.asn_range_end != null)
	);

	function handleCorrelationClick(type: string, value: string) {
		if (value && onCorrelationClick) {
			onCorrelationClick(type, value);
		}
	}
</script>

{#if !hasFields && !hasDnssec && !hasStatuses && !hasNameservers}
	<EmptyState compact title="No registration data" />
{:else}
	<div class="space-y-5 py-1">
		{#if showAlert}
			<Alert.Root
				variant={urgency === 'expired' || urgency === 'critical' ? 'destructive' : 'default'}
			>
				{#if urgency === 'expired' || urgency === 'critical'}
					<OctagonAlert class="h-4 w-4" />
				{:else}
					<TriangleAlert class="h-4 w-4" />
				{/if}
				<Alert.Title>
					{#if urgency === 'expired'}
						Domain expired
					{:else if urgency === 'critical'}
						Expiration imminent
					{:else}
						Expiration approaching
					{/if}
				</Alert.Title>
				<Alert.Description>{alertMessage}</Alert.Description>
			</Alert.Root>
		{/if}

		{#if hasFields}
			<div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
				{#if record.registrant_name}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<UserRound class="h-3 w-3" />
							Registrant
						</div>
						<Hint text="Records sharing this registrant">
							{#snippet child(props)}
								<button
									{...props}
									type="button"
									class="hit-24 text-sm font-medium text-left hover:text-primary transition-colors cursor-pointer inline-flex items-center gap-1 group"
									onclick={() => handleCorrelationClick('registrant_name', record.registrant_name)}
								>
									{record.registrant_name}
									<ExternalLink
										class="h-3 w-3 opacity-0 group-hover:opacity-60 transition-opacity"
									/>
								</button>
							{/snippet}
						</Hint>
						{#if record.registrant_email}
							<p class="text-xs text-muted-foreground">{record.registrant_email}</p>
						{/if}
					</div>
				{/if}

				{#if record.registrar_name}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<Building class="h-3 w-3" />
							Registrar
						</div>
						<Hint text="Records sharing this registrar">
							{#snippet child(props)}
								<button
									{...props}
									type="button"
									class="hit-24 text-sm font-medium text-left hover:text-primary transition-colors cursor-pointer inline-flex items-center gap-1 group"
									onclick={() => handleCorrelationClick('registrar_name', record.registrar_name)}
								>
									{record.registrar_name}
									<ExternalLink
										class="h-3 w-3 opacity-0 group-hover:opacity-60 transition-opacity"
									/>
								</button>
							{/snippet}
						</Hint>
						{#if record.abuse_email}
							<div class="flex items-center gap-1 mt-0.5">
								<Mail class="h-3 w-3 text-muted-foreground" />
								<a
									href="mailto:{record.abuse_email}"
									class="hit-24 text-xs text-muted-foreground hover:text-foreground transition-colors"
								>
									{record.abuse_email}
								</a>
							</div>
						{/if}
					</div>
				{/if}

				{#if record.network_cidr}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<Cable class="h-3 w-3" />
							Network
						</div>
						<Hint text="Records in this network">
							{#snippet child(props)}
								<button
									{...props}
									type="button"
									class="hit-24 text-sm font-medium font-mono text-left hover:text-primary transition-colors cursor-pointer inline-flex items-center gap-1 group"
									onclick={() => handleCorrelationClick('network_cidr', record.network_cidr)}
								>
									{record.network_cidr}
									<ExternalLink
										class="h-3 w-3 opacity-0 group-hover:opacity-60 transition-opacity"
									/>
								</button>
							{/snippet}
						</Hint>
						{#if record.ip_version}
							<p class="text-xs text-muted-foreground">IPv{record.ip_version}</p>
						{/if}
					</div>
				{/if}

				{#if record.country}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<Flag class="h-3 w-3" />
							Country
						</div>
						<p class="text-sm font-medium">{record.country}</p>
					</div>
				{/if}

				{#if record.registration_date}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<CalendarDays class="h-3 w-3" />
							Registered
						</div>
						<p class="text-sm font-medium">{formatShortDate(record.registration_date)}</p>
						{#if domainAge}
							<p class="text-xs text-muted-foreground">{domainAge}</p>
						{/if}
					</div>
				{/if}

				{#if record.last_changed_date}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<CalendarCheck class="h-3 w-3" />
							Last changed
						</div>
						<p class="text-sm font-medium">{formatShortDate(record.last_changed_date)}</p>
					</div>
				{/if}

				{#if record.expiration_date}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide uppercase {urgency ===
								'expired' || urgency === 'critical'
								? 'text-destructive'
								: urgency === 'warning'
									? 'text-warning'
									: 'text-muted-foreground'}"
						>
							<CalendarClock class="h-3 w-3" />
							Expires
						</div>
						<p class="text-sm font-medium">{formatShortDate(record.expiration_date)}</p>
						{#if expirationLabel}
							<p
								class="text-xs font-medium {urgency === 'expired' || urgency === 'critical'
									? 'text-destructive'
									: urgency === 'warning'
										? 'text-warning'
										: 'text-muted-foreground'}"
							>
								{expirationLabel}
							</p>
						{/if}
					</div>
				{/if}

				{#if record.whois_server}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<MonitorCog class="h-3 w-3" />
							WHOIS server
						</div>
						<p class="text-sm font-mono text-muted-foreground">{record.whois_server}</p>
					</div>
				{/if}

				{#if record.rir}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<Hash class="h-3 w-3" />
							RIR
						</div>
						<p class="text-sm font-medium">{record.rir}</p>
					</div>
				{/if}

				{#if record.asn_range_start != null && record.asn_range_end != null}
					<div class="space-y-1">
						<div
							class="flex items-center gap-1.5 text-2xs tracking-wide text-muted-foreground uppercase"
						>
							<Network class="h-3 w-3" />
							ASN range
						</div>
						<p class="text-sm font-mono">{record.asn_range_start} – {record.asn_range_end}</p>
					</div>
				{/if}
			</div>
		{/if}

		<!-- DNSSEC -->
		{#if hasDnssec}
			{#if hasFields}<Separator />{/if}
			<div class="flex items-center gap-2">
				{#if record.dnssec}
					<ShieldCheck class="h-4 w-4 text-foreground" />
					<span class="text-sm font-medium text-foreground">DNSSEC enabled</span>
				{:else}
					<ShieldX class="h-4 w-4 text-muted-foreground" />
					<span class="text-sm text-muted-foreground">DNSSEC not enabled</span>
				{/if}
			</div>
		{/if}

		<!-- Domain statuses -->
		{#if hasStatuses}
			{#if hasFields || hasDnssec}<Separator />{/if}
			<div>
				<SectionHead title="Domain status" />
				<div class="mt-2 flex flex-wrap gap-1.5">
					{#each record.domain_status as status (status)}
						<Badge
							variant="outline"
							class="text-xs font-normal text-muted-foreground border-border/60"
						>
							{status}
						</Badge>
					{/each}
				</div>
			</div>
		{/if}

		<!-- Nameservers -->
		{#if hasNameservers}
			{#if hasFields || hasDnssec || hasStatuses}<Separator />{/if}
			<div>
				<SectionHead title="Nameservers" />
				<div class="mt-2 flex flex-wrap gap-1.5">
					{#each record.nameservers as ns (ns)}
						<Hint text="Records on this nameserver">
							{#snippet child(props)}
								<button
									{...props}
									type="button"
									class="cursor-pointer"
									onclick={() => handleCorrelationClick('nameserver', ns)}
								>
									<Badge
										variant="outline"
										class="text-xs font-mono font-normal gap-1.5 hover:bg-accent hover:border-primary/30 transition-colors"
									>
										<Server class="h-3 w-3 text-muted-foreground" />
										{ns}
									</Badge>
								</button>
							{/snippet}
						</Hint>
					{/each}
				</div>
			</div>
		{/if}
	</div>
{/if}
