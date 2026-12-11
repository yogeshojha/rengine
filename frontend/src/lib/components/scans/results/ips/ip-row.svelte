<script lang="ts">
	import { toast } from 'svelte-sonner';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import Copy from '@lucide/svelte/icons/copy';
	import Filter from '@lucide/svelte/icons/filter';
	import Globe from '@lucide/svelte/icons/globe';
	import Network from '@lucide/svelte/icons/network';
	import Plug from '@lucide/svelte/icons/plug';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Lock from '@lucide/svelte/icons/lock';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import * as Tooltip from '$lib/components/ui/tooltip';
	import { Button } from '$lib/components/ui/button';
	import { Badge } from '$lib/components/ui/badge';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import CopyButton from '$lib/components/copy-button.svelte';
	import Hint from '$lib/components/hint.svelte';
	import TargetCell from '../table/target-cell.svelte';
	import OverflowPopover from '../table/overflow-popover.svelte';
	import HighlightText from '../table/highlight-text.svelte';
	import TechIcon from '../tech-icon.svelte';
	import IpHoverCard from './ip-hover-card.svelte';
	import PortHoverCard from '../port-hover-card.svelte';
	import PortOverflow from '../port-overflow.svelte';
	import CountryFlag from '../country-flag.svelte';
	import { stopProp } from '$lib/utilities';
	import { plural } from '$lib/utilities/strings';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { isPrivateIp } from '$lib/utilities/scan-correlation';
	import { isSensitivePort, SENSITIVE_HELP, SENSITIVE_LABEL } from '$lib/config/service-classes';
	import {
		excludeToken,
		exactToken,
		filterToken,
		type IpGroupRead
	} from '$lib/utilities/scan-insights';
	import type { ServiceRead } from '$lib/utilities/services';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn,
		REVEAL
	} from '../table/columns';
	import { IP_LEAD_COLUMNS } from './columns';
	import RecheckChip from '../recheck-chip.svelte';
	import type { Recheck } from '$lib/types/recheck';

	interface Props {
		group: IpGroupRead;
		index: number;
		term?: string;
		columns: TableColumn[];
		checked: boolean;
		onCheck: (ip: string) => void;
		selected: boolean;
		focused: boolean;
		pad: string;
		onOpen: (g: IpGroupRead) => void;
		onFilter: (token: string) => void;
		onHosts: (filter: string) => void;
		onServices: (filter: string) => void;
		loadServices: (ip: string) => Promise<ServiceRead[]>;
		recheck?: Recheck | null;
	}

	let {
		group: g,
		index,
		term = '',
		columns,
		checked,
		onCheck,
		selected,
		focused,
		pad,
		onOpen,
		onFilter,
		onHosts,
		onServices,
		loadServices,
		recheck = null
	}: Props = $props();

	const MAX_PORTS = 4;
	const MAX_HOSTS = 2;

	let ptr = $derived(g.ptr_hostnames ?? []);
	let ports = $derived(g.ports ?? []);
	// port badge digits the w-44 column fits beside the +N trigger
	const PORT_DIGITS = 16;
	let shownPorts = $derived.by(() => {
		let digits = 0;
		let n = 0;
		for (const p of ports.slice(0, MAX_PORTS)) {
			digits += String(p.number).length;
			if (n > 0 && digits > PORT_DIGITS) break;
			n++;
		}
		return n;
	});
	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	let hosts = $derived(g.hosts ?? []);
	let facts = $derived(
		[
			[g.asn ? `AS${g.asn}` : '', g.asn_org ?? ''].filter(Boolean).join(' '),
			g.host_count ? plural(g.host_count, WEB.noun) : '',
			g.port_count ? plural(g.port_count, 'port') : '',
			g.country ?? ''
		].filter(Boolean)
	);
	let priv = $derived(isPrivateIp(g.ip));
	let tone = $derived(rowTone(selected || checked, focused));
	let pin = $derived(pinTone(selected || checked, focused));

	function pivot(e: Event, token: string) {
		stopProp(e);
		onFilter(token);
	}
	async function copy(text: string) {
		if (await writeClipboard(text)) toast.success('Copied');
	}
</script>

<div
	class="group flex cursor-pointer items-center gap-3 px-4 transition-colors {pad} {tone}"
	role="row"
	tabindex={0}
	data-ip-row-index={index}
	aria-label="Open {g.ip}"
	onclick={() => onOpen(g)}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen(g);
		}
	}}
>
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="hidden shrink-0 sm:flex" onclick={stopProp}>
		<Checkbox
			{checked}
			onCheckedChange={() => onCheck(g.ip)}
			aria-label="Select {g.ip}"
			class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
		/>
	</div>

	<div role="cell" class="flex flex-col gap-1 {IP_LEAD_COLUMNS[0].width}">
		<div class="flex items-start gap-1.5">
			<Tooltip.Root>
				<Tooltip.Trigger>
					{#snippet child({ props })}
						<span {...props} class="flex h-5 shrink-0 items-center">
							<span
								class="size-1.5 rounded-full {g.is_alive ? 'bg-success' : 'bg-muted-foreground/40'}"
							></span>
						</span>
					{/snippet}
				</Tooltip.Trigger>
				<Tooltip.Content side="right">
					{g.is_alive ? 'Responding' : 'No response'}
				</Tooltip.Content>
			</Tooltip.Root>
			<span class="min-w-0 leading-5 wrap-anywhere">
				<IpHoverCard group={g}>
					{#if priv}
						<span
							class="inline-flex h-5 items-center gap-1 rounded border border-warning/30 bg-warning/10 px-1.5 align-top text-warning"
						>
							<Lock class="size-3 shrink-0" />
							<span class="font-mono text-sm leading-5 font-medium">
								<HighlightText text={g.ip} {term} />
							</span>
						</span>
					{:else}
						<span class="font-mono text-sm leading-5 font-medium">
							<HighlightText text={g.ip} {term} />
						</span>
					{/if}
				</IpHoverCard>
			</span>
			{#if g.version === 6}
				<span class="flex h-5 shrink-0 items-center">
					<Badge variant="outline" class="px-1 text-2xs font-normal text-muted-foreground">
						IPv6
					</Badge>
				</span>
			{/if}
			{#if g.is_cdn}
				<button
					type="button"
					class="hit-24 flex h-5 shrink-0 items-center"
					onclick={(e) => pivot(e, filterToken('cdn', g.cdn_name ?? 'yes'))}
				>
					<Badge variant="info" class="gap-1 px-1 text-2xs font-normal">
						<TechIcon name={g.cdn_name ?? ''} class="size-2.5" />
						{g.cdn_name ?? 'CDN'}
					</Badge>
				</button>
			{/if}
			{#if g.has_sensitive}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<button
								{...props}
								type="button"
								class="hit-24 flex h-5 shrink-0 items-center gap-1 rounded border border-warning/30 bg-warning/10 px-1.5 text-xs font-medium text-warning"
								onclick={(e) => pivot(e, 'is:sensitive')}
							>
								<TriangleAlert class="size-3" />
								{SENSITIVE_LABEL}
							</button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>{SENSITIVE_HELP} is open</Tooltip.Content>
				</Tooltip.Root>
			{/if}
			<span class="hidden h-5 shrink-0 items-center sm:flex">
				<CopyButton value={g.ip} class="transition-opacity {REVEAL}" />
			</span>
		</div>

		{#if facts.length}
			<span class="text-xs wrap-anywhere text-muted-foreground sm:hidden">{facts.join(' · ')}</span>
		{/if}

		{#if recheck}
			<div class="flex items-center">
				<RecheckChip {recheck} onclick={() => onOpen(g)} />
			</div>
		{/if}

		{#if ptr.length}
			<div class="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
				<Hint text={ptr.join(', ')}>
					{#snippet child(props)}
						<button
							{...props}
							type="button"
							class="min-w-0 truncate font-mono hover:text-foreground"
							onclick={(e) => pivot(e, filterToken('ptr', ptr[0]))}
						>
							<HighlightText text={ptr[0]} {term} />
						</button>
					{/snippet}
				</Hint>
				{#if ptr.length > 1}
					<span class="shrink-0 text-muted-foreground">+{ptr.length - 1}</span>
				{/if}
			</div>
		{/if}
	</div>

	<div role="cell" class={IP_LEAD_COLUMNS[1].width}>
		{#if g.asn}
			<Hint text="Filter to AS{g.asn}">
				{#snippet child(props)}
					<button
						{...props}
						type="button"
						class="hit-24 block min-w-0 max-w-full text-left"
						onclick={(e) => pivot(e, `asn:${g.asn}`)}
					>
						<span class="block font-mono text-xs hover:text-primary">AS{g.asn}</span>
						{#if g.asn_org}
							<span class="block text-xs wrap-anywhere text-muted-foreground">
								<HighlightText text={g.asn_org} {term} />
							</span>
						{/if}
					</button>
				{/snippet}
			</Hint>
		{:else}
			<span class="text-xs text-muted-foreground">—</span>
		{/if}
	</div>

	{#each columns as col (col.key)}
		<div role="cell" class={columnCell(col)}>
			{#if col.key === 'target'}
				<TargetCell values={g.targets} {onFilter} />
			{:else if col.key === 'ports'}
				{#if ports.length}
					<div class="flex flex-wrap items-center gap-0.5">
						{#each ports.slice(0, shownPorts) as p (p.id)}
							<PortHoverCard
								port={p.number}
								load={() => loadServices(g.ip)}
								address={g.ip}
								onServices={(n) => onServices(`${filterToken('ip', g.ip)} port:${n}`)}
							>
								<button type="button" onclick={(e) => pivot(e, `port:${p.number}`)}>
									<Badge
										variant="outline"
										class="min-w-6 cursor-pointer px-1 font-mono text-2xs font-normal hover:bg-accent {isSensitivePort(
											p.number
										)
											? 'border-warning/40 text-warning'
											: ''}"
									>
										{p.number}
									</Badge>
								</button>
							</PortHoverCard>
						{/each}
						<PortOverflow
							ports={ports.map((p) => p.number)}
							shown={shownPorts}
							load={() => loadServices(g.ip)}
							onSelect={(p) => onFilter(`port:${p}`)}
						/>
					</div>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'hosts'}
				{#if g.host_count}
					<div class="flex min-w-0 flex-wrap items-center gap-1">
						{#each hosts.slice(0, MAX_HOSTS) as h (h)}
							<Hint text="Open {h} in Web assets">
								{#snippet child(props)}
									<button
										{...props}
										type="button"
										class="hit-24 max-w-full min-w-0"
										onclick={(e) => {
											stopProp(e);
											onHosts(exactToken('host', h));
										}}
									>
										<Badge
											variant="outline"
											class="h-auto max-w-full cursor-pointer text-left font-mono text-2xs font-normal whitespace-normal hover:bg-accent"
										>
											<span class="wrap-anywhere">{h}</span>
										</Badge>
									</button>
								{/snippet}
							</Hint>
						{/each}
						<OverflowPopover
							class="shrink-0"
							items={hosts}
							shown={MAX_HOSTS}
							label="web assets"
							mono
							onSelect={(h) => onHosts(exactToken('host', h))}
						/>
					</div>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'country'}
				{#if g.country}
					<button
						type="button"
						class="text-xs text-muted-foreground hover:text-foreground"
						onclick={(e) => pivot(e, exactToken('country', g.country ?? ''))}
					>
						<CountryFlag code={g.country} />
					</button>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'prefix'}
				{#if g.prefix}
					<button
						type="button"
						class="min-w-0 truncate font-mono text-xs text-muted-foreground hover:text-foreground"
						onclick={(e) => pivot(e, exactToken('prefix', g.prefix ?? ''))}
					>
						{g.prefix}
					</button>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'ptr'}
				<Hint text={ptr.join(', ')}>
					{#snippet child(props)}
						<span {...props} class="min-w-0 truncate font-mono text-xs text-muted-foreground">
							{ptr.join(', ') || '—'}
						</span>
					{/snippet}
				</Hint>
			{:else if col.key === 'assets'}
				<span class="text-xs tabular-nums text-muted-foreground">
					{g.asset_count || '—'}
				</span>
			{/if}
		</div>
	{/each}

	<div role="cell" class={ACTIONS_PIN}>
		<div class="{ACTIONS_BODY} {pin}">
			{#if g.host_count}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<Button
								{...props}
								variant="ghost"
								size="icon-sm"
								class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
								onclick={(e) => {
									stopProp(e);
									onHosts(filterToken('ip', g.ip));
								}}
								aria-label="Web assets on {g.ip}"
							>
								<Globe />
							</Button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>Web assets on this address</Tooltip.Content>
				</Tooltip.Root>
			{/if}
			<Hint text="Hide all {g.ip}">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon-sm"
						class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
						aria-label="Hide all {g.ip}"
						onclick={(e) => {
							e.stopPropagation();
							onFilter(excludeToken('ip', g.ip));
						}}
					>
						<EyeOff />
					</Button>
				{/snippet}
			</Hint>
			<DropdownMenu.Root>
				<DropdownMenu.Trigger onclick={stopProp} onkeydown={stopProp}>
					{#snippet child({ props })}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="size-7"
							aria-label="More actions for {g.ip}"
						>
							<Ellipsis />
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end" class="w-52" onclick={stopProp}>
					<DropdownMenu.Group>
						<DropdownMenu.Item onclick={() => copy(g.ip)}>
							<Copy /> Copy address
						</DropdownMenu.Item>
						{#if g.host_count}
							<DropdownMenu.Item onclick={() => onHosts(filterToken('ip', g.ip))}>
								<Globe /> Web assets on this address
							</DropdownMenu.Item>
						{/if}
						{#if g.port_count}
							<DropdownMenu.Item onclick={() => onServices(filterToken('ip', g.ip))}>
								<Plug /> Services on this address
							</DropdownMenu.Item>
						{/if}
						<DropdownMenu.Item onclick={() => onFilter(excludeToken('ip', g.ip))}>
							<EyeOff /> Hide all {g.ip}
						</DropdownMenu.Item>
					</DropdownMenu.Group>
					<DropdownMenu.Separator />
					<DropdownMenu.Group>
						<DropdownMenu.Label>Pivot</DropdownMenu.Label>
						{#if g.asn}
							<DropdownMenu.Item onclick={() => onFilter(`asn:${g.asn}`)}>
								<Network /> Same network
							</DropdownMenu.Item>
						{/if}
						{#if g.prefix}
							<DropdownMenu.Item onclick={() => onFilter(exactToken('prefix', g.prefix ?? ''))}>
								<Network /> Same prefix
							</DropdownMenu.Item>
						{/if}
						{#if g.country}
							<DropdownMenu.Item onclick={() => onFilter(exactToken('country', g.country ?? ''))}>
								<Filter /> Same country
							</DropdownMenu.Item>
						{/if}
						{#if priv}
							<DropdownMenu.Item onclick={() => onFilter('is:private')}>
								<Lock /> Private addresses
							</DropdownMenu.Item>
						{/if}
						{#if g.cdn_name}
							<DropdownMenu.Item onclick={() => onFilter(filterToken('cdn', g.cdn_name ?? ''))}>
								<Filter /> Same CDN
							</DropdownMenu.Item>
						{/if}
					</DropdownMenu.Group>
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		</div>
	</div>
</div>
