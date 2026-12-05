<script lang="ts">
	import { toast } from 'svelte-sonner';
	import NewBadge from '$lib/components/new-badge.svelte';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import Copy from '@lucide/svelte/icons/copy';
	import Filter from '@lucide/svelte/icons/filter';
	import Globe from '@lucide/svelte/icons/globe';
	import Network from '@lucide/svelte/icons/network';
	import Server from '@lucide/svelte/icons/server';
	import Lock from '@lucide/svelte/icons/lock';
	import ExternalLink from '@lucide/svelte/icons/external-link';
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
	import ServiceIcon from './service-icon.svelte';
	import CountryFlag from '../country-flag.svelte';
	import { stopProp } from '$lib/utilities';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { httpStatusTextClass } from '$lib/utilities/scan-correlation';
	import { excludeToken, exactToken, filterToken } from '$lib/utilities/scan-insights';
	import { productBrand } from '$lib/utilities/services';
	import {
		PASSIVE_PORT_SOURCES,
		PORT_SOURCE_HELP,
		PORT_SOURCE_LABELS,
		SENSITIVE_HELP,
		SERVICE_CLASS_FILL,
		serviceClassLabel
	} from '$lib/config/service-classes';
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
	import RecheckChip from '../recheck-chip.svelte';
	import type { Recheck } from '$lib/types/recheck';
	import { SERVICE_LEAD_COLUMNS } from './columns';
	import { bracketed, hostPort } from '$lib/utilities/net';
	import { externalHref } from '$lib/utilities/links';
	import { AI_ICON, AI_YES, aiQuery, aiServiceLabel } from '$lib/config/ai-services';

	interface Props {
		service: ServiceRead;
		index: number;
		term?: string;
		columns: TableColumn[];
		checked: boolean;
		onCheck: (id: string) => void;
		selected: boolean;
		focused: boolean;
		pad: string;
		onOpen: (s: ServiceRead) => void;
		onFilter: (token: string) => void;
		onHosts: (filter: string) => void;
		onAddress: (filter: string) => void;
		recheck?: Recheck | null;
	}

	let {
		service: s,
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
		onAddress,
		recheck = null
	}: Props = $props();

	const MAX_HOSTS = 2;

	let hosts = $derived(s.hosts ?? []);
	let endpoint = $derived(hostPort(s.ip, s.port));
	let passive = $derived(PASSIVE_PORT_SOURCES.has(s.source));
	let aiServices = $derived(s.ai_services ?? []);
	let aiModels = $derived(s.ai_models ?? []);
	let software = $derived(s.product ? (s.version ? `${s.product} ${s.version}` : s.product) : null);
	let tone = $derived(rowTone(selected || checked, focused));
	let pin = $derived(pinTone(selected || checked, focused));
	let fill = $derived(SERVICE_CLASS_FILL[s.service_class]);
	let tile = $derived(
		`background:color-mix(in oklch, ${fill} 14%, transparent);box-shadow:inset 0 0 0 1px color-mix(in oklch, ${fill} 30%, transparent)`
	);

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
	data-row-index={index}
	aria-label="Open {endpoint}"
	onclick={() => onOpen(s)}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen(s);
		}
	}}
>
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="hidden shrink-0 sm:flex" onclick={stopProp}>
		<Checkbox
			{checked}
			onCheckedChange={() => onCheck(s.id)}
			aria-label="Select {endpoint}"
			class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
		/>
	</div>

	<div role="cell" class="flex flex-col gap-1 {SERVICE_LEAD_COLUMNS[0].width}">
		<div class="flex flex-wrap items-start gap-x-1.5 gap-y-1">
			<span class="flex min-w-0 items-start gap-2">
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<span {...props} class="flex h-5 shrink-0 items-center">
								<span class="flex size-6 items-center justify-center rounded-md" style={tile}>
									<ServiceIcon
										service={s.service_name}
										serviceClass={s.service_class}
										product={s.product}
										class="size-4"
									/>
								</span>
							</span>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content side="right">{serviceClassLabel(s.service_class)}</Tooltip.Content>
				</Tooltip.Root>
				<Tooltip.Root open={s.is_sensitive ? undefined : false}>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<span {...props} class="min-w-0 leading-5 wrap-anywhere">
								<span
									class="font-mono text-sm leading-5 font-medium {s.is_sensitive
										? 'text-warning'
										: ''}"
								>
									<HighlightText text={bracketed(s.ip)} {term} /><span
										class={s.is_sensitive ? 'text-warning' : 'text-muted-foreground'}>:</span
									><HighlightText text={String(s.port)} {term} />
								</span>
							</span>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>{SENSITIVE_HELP}</Tooltip.Content>
				</Tooltip.Root>
			</span>

			{#if s.service_name}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<button
								{...props}
								type="button"
								class="hit-24 flex h-5 shrink-0 items-center"
								onclick={(e) => pivot(e, exactToken('service', s.service_name ?? ''))}
							>
								<Badge variant="secondary" class="px-1.5 font-mono text-2xs font-normal">
									{s.service_name}
								</Badge>
							</button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content side="bottom" class="max-w-72">
						{#if s.description}
							<span class="block">{s.description}</span>
							{#if s.registered}
								<span class="block text-muted-foreground">
									IANA registration for port {s.port}. The running service is not identified.
								</span>
							{/if}
						{:else}
							Filter to {s.service_name}
						{/if}
					</Tooltip.Content>
				</Tooltip.Root>
			{/if}
			{#if aiServices.length}
				{#snippet aiChip(props: Record<string, unknown>)}
					<button
						{...props}
						type="button"
						class="hit-24 flex h-5 shrink-0 items-center"
						onclick={(e) => pivot(e, aiQuery(aiServices.length === 1 ? aiServices[0] : AI_YES))}
					>
						<Badge variant="outline" class="gap-1 px-1.5 text-2xs font-normal">
							<AI_ICON class="size-3" />
							{aiServices.map(aiServiceLabel).join(' · ')}
						</Badge>
					</button>
				{/snippet}
				{#if aiModels.length}
					<Hint text="Models listed · {aiModels.join(', ')}">
						{#snippet child(props)}
							{@render aiChip(props)}
						{/snippet}
					</Hint>
				{:else}
					{@render aiChip({})}
				{/if}
			{/if}
			{#if s.is_new}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<button
								{...props}
								type="button"
								class="hit-24 flex h-5 shrink-0 items-center"
								onclick={(e) => pivot(e, 'is:new')}
							>
								<NewBadge />
							</button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>Not open in an earlier scan of this target</Tooltip.Content>
				</Tooltip.Root>
			{/if}
			{#if s.tls}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<span {...props} class="flex h-5 shrink-0 items-center text-muted-foreground">
								<Lock class="size-3" />
							</span>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>Negotiates TLS</Tooltip.Content>
				</Tooltip.Root>
			{/if}
			{#if s.is_cdn}
				<button
					type="button"
					class="hit-24 flex h-5 shrink-0 items-center"
					onclick={(e) => pivot(e, filterToken('cdn', s.cdn_name ?? 'yes'))}
				>
					<Badge variant="info" class="gap-1 px-1 text-2xs font-normal">
						<TechIcon name={s.cdn_name ?? ''} class="size-2.5" />
						{s.cdn_name ?? 'CDN'}
					</Badge>
				</button>
			{/if}
			<span class="hidden h-5 shrink-0 items-center sm:flex">
				<CopyButton value={endpoint} class="transition-opacity {REVEAL}" />
			</span>
		</div>

		{#if recheck}
			<div class="flex items-center">
				<RecheckChip {recheck} onclick={() => onOpen(s)} />
			</div>
		{/if}

		{#if passive}
			<Hint text={PORT_SOURCE_HELP[s.source]}>
				{#snippet child(props)}
					<button
						{...props}
						type="button"
						class="hit-24 flex w-fit items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
						onclick={(e) => pivot(e, 'is:passive')}
					>
						<span class="size-1 rounded-full bg-muted-foreground/50"></span>
						Not observed directly
					</button>
				{/snippet}
			</Hint>
		{:else if s.banner && !software}
			<Hint text={s.banner}>
				{#snippet child(props)}
					<span
						{...props}
						class="line-clamp-2 min-w-0 font-mono text-xs wrap-anywhere text-muted-foreground"
					>
						<HighlightText text={s.banner ?? ''} {term} />
					</span>
				{/snippet}
			</Hint>
		{/if}
	</div>

	<div role="cell" class={SERVICE_LEAD_COLUMNS[1].width}>
		{#if software}
			<Hint text={s.banner ?? software}>
				{#snippet child(props)}
					<button
						{...props}
						type="button"
						class="hit-24 block min-w-0 max-w-full text-left"
						onclick={(e) => pivot(e, exactToken('product', s.product ?? ''))}
					>
						<span class="flex items-start gap-1.5">
							<span class="flex h-4 shrink-0 items-center">
								<TechIcon name={productBrand(s.product)} class="size-3.5" />
							</span>
							<span class="min-w-0 text-xs leading-4 wrap-anywhere hover:text-primary">
								<HighlightText text={software} {term} />
							</span>
						</span>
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
				<TargetCell value={s.target_value} {onFilter} />
			{:else if col.key === 'hosts'}
				{#if s.host_count}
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
			{:else if col.key === 'web'}
				{#if s.is_http}
					<div class="flex min-w-0 items-center gap-1.5">
						{#if s.status_code != null}
							<button
								type="button"
								class="hit-24 shrink-0 font-mono text-xs tabular-nums {httpStatusTextClass(
									s.status_code
								)} hover:text-primary"
								onclick={(e) => pivot(e, `status:${s.status_code}`)}
							>
								{s.status_code}
							</button>
						{/if}
						<Hint text={s.title}>
							{#snippet child(props)}
								<span {...props} class="min-w-0 truncate text-xs text-muted-foreground">
									{s.title ?? '—'}
								</span>
							{/snippet}
						</Hint>
						{#if s.web_count > 1}
							<span class="shrink-0 text-xs text-muted-foreground">+{s.web_count - 1}</span>
						{/if}
					</div>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'network'}
				{#if s.asn}
					<Hint text="Filter to AS{s.asn}">
						{#snippet child(props)}
							<button
								{...props}
								type="button"
								class="hit-24 block min-w-0 max-w-full text-left"
								onclick={(e) => pivot(e, `asn:${s.asn}`)}
							>
								<span class="block font-mono text-xs hover:text-primary">AS{s.asn}</span>
								{#if s.asn_org}
									<span class="block text-xs wrap-anywhere text-muted-foreground">
										<HighlightText text={s.asn_org} {term} />
									</span>
								{/if}
							</button>
						{/snippet}
					</Hint>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'country'}
				{#if s.country}
					<button
						type="button"
						class="text-xs text-muted-foreground hover:text-foreground"
						onclick={(e) => pivot(e, exactToken('country', s.country ?? ''))}
					>
						<CountryFlag code={s.country} />
					</button>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{:else if col.key === 'evidence'}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<button
								{...props}
								type="button"
								class="hit-line min-w-0 truncate text-xs text-muted-foreground hover:text-foreground"
								onclick={(e) => pivot(e, exactToken('source', s.source))}
							>
								{PORT_SOURCE_LABELS[s.source] ?? s.source}
							</button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>{PORT_SOURCE_HELP[s.source] ?? s.source}</Tooltip.Content>
				</Tooltip.Root>
			{/if}
		</div>
	{/each}

	<div role="cell" class={ACTIONS_PIN}>
		<div class="{ACTIONS_BODY} {pin}">
			{#if s.url}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<Button
								{...props}
								variant="ghost"
								size="icon-sm"
								href={externalHref(s.url)}
								target="_blank"
								rel="noopener noreferrer"
								aria-label="Open {s.url}"
								class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
								onclick={stopProp}
							>
								<ExternalLink />
							</Button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>Open in a new tab</Tooltip.Content>
				</Tooltip.Root>
			{/if}
			<Hint text="Hide all port {s.port}">
				{#snippet child(props)}
					<Button
						{...props}
						variant="ghost"
						size="icon-sm"
						class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
						aria-label="Hide all port {s.port}"
						onclick={(e) => {
							e.stopPropagation();
							onFilter(excludeToken('port', String(s.port)));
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
							aria-label="More actions for {endpoint}"
						>
							<Ellipsis />
						</Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end" class="w-56" onclick={stopProp}>
					<DropdownMenu.Group>
						<DropdownMenu.Item onclick={() => copy(endpoint)}>
							<Copy /> Copy address and port
						</DropdownMenu.Item>
						<DropdownMenu.Item onclick={() => onAddress(filterToken('ip', s.ip))}>
							<Server /> Open in IP addresses
						</DropdownMenu.Item>
						{#if s.host_count}
							<DropdownMenu.Item onclick={() => onHosts(filterToken('ip', s.ip))}>
								<Globe /> Web assets on this address
							</DropdownMenu.Item>
						{/if}
						<DropdownMenu.Item onclick={() => onFilter(excludeToken('port', String(s.port)))}>
							<EyeOff /> Hide all port {s.port}
						</DropdownMenu.Item>
						<DropdownMenu.Item onclick={() => onFilter(excludeToken('ip', s.ip))}>
							<EyeOff /> Hide all {s.ip}
						</DropdownMenu.Item>
					</DropdownMenu.Group>
					<DropdownMenu.Separator />
					<DropdownMenu.Group>
						<DropdownMenu.Label>Pivot</DropdownMenu.Label>
						<DropdownMenu.Item onclick={() => onFilter(`port:${s.port}`)}>
							<Filter /> Same port
						</DropdownMenu.Item>
						{#if s.service_name}
							<DropdownMenu.Item
								onclick={() => onFilter(exactToken('service', s.service_name ?? ''))}
							>
								<Filter /> Same service
							</DropdownMenu.Item>
						{/if}
						{#if s.product}
							<DropdownMenu.Item onclick={() => onFilter(exactToken('product', s.product ?? ''))}>
								<Filter /> Same software
							</DropdownMenu.Item>
						{/if}
						{#if s.asn}
							<DropdownMenu.Item onclick={() => onFilter(`asn:${s.asn}`)}>
								<Network /> Same network
							</DropdownMenu.Item>
						{/if}
						<DropdownMenu.Item onclick={() => onFilter(`class:${s.service_class}`)}>
							<Filter /> Same service class
						</DropdownMenu.Item>
					</DropdownMenu.Group>
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		</div>
	</div>
</div>
