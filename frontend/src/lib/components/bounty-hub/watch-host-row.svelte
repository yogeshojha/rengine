<script lang="ts">
	import BellOffIcon from '@lucide/svelte/icons/bell-off';
	import BellIcon from '@lucide/svelte/icons/bell';
	import ScanSearchIcon from '@lucide/svelte/icons/scan-search';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import Hint from '$lib/components/hint.svelte';
	import ScreenshotThumb from '$lib/components/scans/results/screenshot-thumb.svelte';
	import { HOST_STATE_VARIANT } from '$lib/config/watch';
	import { ROUTES } from '$lib/config/routes';
	import StatusMark from '$lib/components/scans/results/endpoints/status-mark.svelte';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';
	import { WatchHostState, type WatchHost } from '$lib/types/watch';

	interface Props {
		host: WatchHost;
		muting?: boolean;
		onMute: (host: WatchHost) => void;
	}

	let { host, muting = false, onMute }: Props = $props();

	const MAX_TECH = 4;
	const MAX_IPS = 2;
	const FACT = 'flex min-w-0 gap-3';
	const LABEL = 'w-[5.5rem] shrink-0 text-muted-foreground';
	const muted = $derived(host.state === WatchHostState.Muted);
	const isNew = $derived(
		host.state !== WatchHostState.Known && host.state !== WatchHostState.OutOfScope
	);
</script>

<div class="border-b px-5 py-3 last:border-b-0">
	<div class="flex items-start gap-3">
		{#if host.screenshot_path}
			<ScreenshotThumb
				path={host.screenshot_path}
				alt={host.name}
				class="h-12 w-20 shrink-0"
				preview
			/>
		{/if}
		<div class="min-w-0 flex-1">
			<div class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 leading-5">
				<span class="font-mono text-sm wrap-anywhere">{host.name}</span>
				<Badge variant={HOST_STATE_VARIANT[host.state]} class="h-4 px-1.5 text-2xs">
					{host.state_label}
				</Badge>
				{#if host.is_wildcard && isNew}
					<Badge variant="outline" class="h-4 px-1.5 text-2xs">Wildcard DNS</Badge>
				{/if}
			</div>
			{#if host.reason}
				<p class="text-xs wrap-anywhere text-muted-foreground">{host.reason}</p>
			{/if}
		</div>
		<div class="-my-1 flex shrink-0 items-center gap-1">
			{#if host.scan_id}
				<Hint text="Open the probe">
					{#snippet child(props)}
						<Button
							{...props}
							href={ROUTES.scan(host.scan_id ?? '')}
							variant="ghost"
							size="icon-sm"
							aria-label="Open the probe"
						>
							<ScanSearchIcon class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
			{#if isNew}
				<Hint text={muted ? 'Alerts resume for this host' : 'No further alerts for this host'}>
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon-sm"
							aria-label={muted ? 'Unmute host' : 'Mute host'}
							disabled={muting}
							onclick={() => onMute(host)}
						>
							{#if muted}
								<BellIcon class="size-4" />
							{:else}
								<BellOffIcon class="size-4" />
							{/if}
						</Button>
					{/snippet}
				</Hint>
			{/if}
		</div>
	</div>
	<dl class="mt-1.5 grid grid-cols-1 gap-x-6 gap-y-0.5 text-xs leading-5 sm:grid-cols-2">
		{#if host.status_code !== null}
			<div class={FACT}>
				<dt class={LABEL}>Response</dt>
				<dd class="flex min-w-0 items-baseline gap-2">
					<StatusMark status={host.status_code} probed />
					{#if host.title}<span class="min-w-0 wrap-anywhere">{host.title}</span>{/if}
				</dd>
			</div>
		{/if}
		{#if host.resolved_ips.length > 0}
			<div class={FACT}>
				<dt class={LABEL}>Addresses</dt>
				<dd class="min-w-0 font-mono wrap-anywhere">
					{host.resolved_ips
						.slice(0, MAX_IPS)
						.join(', ')}{#if host.resolved_ips.length > MAX_IPS}<span
							class="ml-1 font-sans text-muted-foreground"
						>
							+{host.resolved_ips.length - MAX_IPS}</span
						>{/if}
				</dd>
			</div>
		{/if}
		{#if host.tech.length > 0}
			<div class={FACT}>
				<dt class={LABEL}>Technologies</dt>
				<dd class="min-w-0 wrap-anywhere">
					{host.tech.slice(0, MAX_TECH).join(', ')}{#if host.tech.length > MAX_TECH}<span
							class="ml-1 text-muted-foreground"
						>
							+{host.tech.length - MAX_TECH}</span
						>{/if}
				</dd>
			</div>
		{/if}
		{#if host.matched_item}
			<div class={FACT}>
				<dt class={LABEL}>Scope</dt>
				<dd class="min-w-0 font-mono wrap-anywhere">
					{host.matched_item.startsWith('.') ? `*${host.matched_item}` : host.matched_item}
				</dd>
			</div>
		{/if}
		{#if host.issuer}
			<div class={FACT}>
				<dt class={LABEL}>Issuer</dt>
				<dd class="min-w-0 wrap-anywhere">
					{host.issuer}
				</dd>
			</div>
		{/if}
		{#if host.sightings > 1}
			<div class={FACT}>
				<dt class={LABEL}>Certificates</dt>
				<dd class="tabular-nums">{formatCount(host.sightings)}</dd>
			</div>
		{/if}
		<div class={FACT}>
			<dt class={LABEL}>First seen</dt>
			<dd>
				<Hint text={formatDateTime(host.first_seen_at)}>
					{#snippet child(props)}
						<span {...props}>{relativeTime(host.first_seen_at)}</span>
					{/snippet}
				</Hint>
			</dd>
		</div>
		{#if host.alerted_at}
			<div class={FACT}>
				<dt class={LABEL}>Alerted</dt>
				<dd>
					<Hint text={formatDateTime(host.alerted_at)}>
						{#snippet child(props)}
							<span {...props}>{relativeTime(host.alerted_at)}</span>
						{/snippet}
					</Hint>
				</dd>
			</div>
		{/if}
	</dl>
</div>
