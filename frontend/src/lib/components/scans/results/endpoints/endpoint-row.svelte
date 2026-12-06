<script lang="ts">
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import NewBadge from '$lib/components/new-badge.svelte';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import { excludeToken, filterToken } from '$lib/utilities/scan-insights';
	import { formatBytes } from '$lib/utilities/format';
	import Copy from '@lucide/svelte/icons/copy';
	import ShieldAlert from '@lucide/svelte/icons/shield-alert';
	import Webhook from '@lucide/svelte/icons/webhook';

	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import Hint from '$lib/components/hint.svelte';
	import HighlightText from '../table/highlight-text.svelte';
	import TechIcon from '../tech-icon.svelte';
	import SourceMarks from './source-marks.svelte';
	import StatusMark from './status-mark.svelte';
	import { ACTIONS_BODY, ACTIONS_PIN, pinTone, rowTone, REVEAL } from '../table/columns';
	import { ENDPOINT_COLUMNS, ENDPOINT_LEAD_COLUMNS, OUTLINE_LEAD_COLUMNS } from './columns';
	import { GUIDE, OUTLINE_ROW_ATTR } from './outline-context';
	import {
		ENDPOINT_CLASS_ICONS,
		ENDPOINT_CLASS_LABELS,
		ENDPOINT_CLASS_TONE,
		API_DOC_INTEREST,
		EndpointSource,
		INTEREST_LABELS,
		SENSITIVE_INTEREST,
		STATIC_CLASSES
	} from '$lib/config/endpoints';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { stopProp } from '$lib/utilities';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import type { EndpointRead } from '$lib/utilities/endpoints';
	import { externalHref } from '$lib/utilities/links';

	interface Props {
		endpoint: EndpointRead;
		columns: string[];
		terms?: string[];
		active?: boolean;
		focused?: boolean;
		pad?: string;
		outline?: boolean;
		depth?: number;
		label?: string;
		rowKey?: string;
		gone?: boolean;
		parentKey?: string;
		checked?: boolean;
		onCheck?: (e: EndpointRead) => void;
		onOpen?: (e: EndpointRead) => void;
		onFilter?: (token: string) => void;
	}

	let {
		endpoint,
		columns,
		terms = [],
		active = false,
		focused = false,
		pad = 'py-3',
		outline = false,
		depth = 0,
		label,
		rowKey,
		gone = false,
		parentKey = '',
		checked = false,
		onCheck,
		onOpen,
		onFilter
	}: Props = $props();

	let shown = $derived(ENDPOINT_COLUMNS.filter((c) => columns.includes(c.key)));
	let ClassIcon = $derived(ENDPOINT_CLASS_ICONS[endpoint.endpoint_class]);
	let classTone = $derived(ENDPOINT_CLASS_TONE[endpoint.endpoint_class] ?? 'text-muted-foreground');
	let sensitive = $derived(endpoint.interest.filter((i) => SENSITIVE_INTEREST.has(i)));
	let testable = $derived(
		endpoint.interest.filter((i) => !SENSITIVE_INTEREST.has(i) && i !== API_DOC_INTEREST)
	);
	let isApi = $derived(
		endpoint.sources.includes(EndpointSource.API_SPEC) ||
			endpoint.interest.includes(API_DOC_INTEREST)
	);
	let isRoot = $derived(endpoint.path === '/');
	let isIndex = $derived(endpoint.filename === null && !label);
	let dirLabel = $derived(isRoot ? '' : endpoint.dir_path);
	let leaf = $derived(label ?? endpoint.filename ?? '/');
	let dim = $derived(STATIC_CLASSES.has(endpoint.endpoint_class));
	let origin = $derived.by(() => {
		if (!isIndex) return '';
		const port = endpoint.port && ![80, 443].includes(endpoint.port) ? `:${endpoint.port}` : '';
		const scheme = endpoint.scheme && endpoint.scheme !== 'https' ? endpoint.scheme : '';
		return scheme || port ? `${scheme || 'https'}${port}` : '';
	});
	let attrs = $derived(
		rowKey
			? {
					[OUTLINE_ROW_ATTR]: rowKey,
					'data-outline-kind': 'leaf',
					'data-outline-name': leaf,
					'data-outline-parent': parentKey
				}
			: {}
	);
</script>

{#snippet badges(compact: boolean)}
	{#if isApi || sensitive.length || testable.length || endpoint.is_new || gone || endpoint.sources.includes(EndpointSource.ROBOTS)}
		<div class="flex flex-wrap items-center gap-1 {compact ? '' : 'mt-1'}">
			{#if isApi}
				<Hint text="Declared in an API schema.">
					{#snippet child(props)}
						<span {...props} class="inline-flex">
							<Badge variant="info" class="h-4 gap-1 px-1.5 text-2xs">
								<Webhook class="size-2.5" />
								API
							</Badge>
						</span>
					{/snippet}
				</Hint>
			{/if}
			{#each sensitive as key (key)}
				<Badge variant="destructive" class="h-4 gap-1 px-1.5 text-2xs">
					<ShieldAlert class="size-2.5" />
					{INTEREST_LABELS[key] ?? key}
				</Badge>
			{/each}
			{#each testable as key (key)}
				<Badge variant="warning" class="h-4 px-1.5 text-2xs">
					{INTEREST_LABELS[key] ?? key}
				</Badge>
			{/each}
			{#if compact && endpoint.is_new}
				<NewBadge />
			{/if}
			{#if endpoint.sources.includes(EndpointSource.ROBOTS)}
				<Hint text="Listed in robots.txt.">
					{#snippet child(props)}
						<span {...props} class="inline-flex">
							<Badge variant="outline" class="h-4 px-1.5 text-2xs font-normal">robots.txt</Badge>
						</span>
					{/snippet}
				</Hint>
			{/if}
			{#if gone}
				<Badge variant="outline" class="h-4 px-1.5 text-2xs font-normal text-muted-foreground">
					Not in this scan
				</Badge>
			{/if}
		</div>
	{/if}
{/snippet}

{#snippet statusCell()}
	<StatusMark status={endpoint.status_code} probed={endpoint.is_probed} />
{/snippet}

<div
	class="group flex items-start gap-3 border-b px-4 text-sm transition-colors {pad} {rowTone(
		active,
		focused
	)}"
	role="row"
	tabindex="0"
	{...attrs}
	onclick={() => onOpen?.(endpoint)}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen?.(endpoint);
		}
	}}
>
	{#if onCheck}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div role="cell" class="hidden h-5 shrink-0 items-center sm:flex" onclick={stopProp}>
			<Checkbox
				{checked}
				onCheckedChange={() => onCheck(endpoint)}
				aria-label="Select {endpoint.url}"
				class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
			/>
		</div>
	{/if}

	{#if outline}
		<div role="cell" class="min-w-0 flex-1 {OUTLINE_LEAD_COLUMNS[0].width}">
			<div class="flex items-start gap-x-1.5 leading-5">
				{#each Array(depth) as _, i (i)}
					<span class={GUIDE}></span>
				{/each}
				<span class="size-4 shrink-0"></span>
				<span class="flex h-5 shrink-0 items-center {dim ? 'text-muted-foreground' : classTone}">
					<ClassIcon class="size-4" />
				</span>
				<span class="flex min-w-0 flex-wrap items-baseline gap-x-1.5 gap-y-1">
					<span class="font-mono text-sm break-all {dim ? 'text-muted-foreground' : 'font-medium'}">
						<HighlightText text={leaf} {terms} />
					</span>
					{#if isIndex}
						<span class="text-2xs text-muted-foreground italic">index</span>
					{/if}
					{#if origin}
						<span class="font-mono text-2xs text-muted-foreground">{origin}</span>
					{/if}
					{#if endpoint.param_count > 0}
						<span class="font-mono text-xs wrap-anywhere text-primary"
							>?{endpoint.params.join('&')}</span
						>
					{/if}
					{@render badges(true)}
				</span>
			</div>
		</div>
		<div role="cell" class="{OUTLINE_LEAD_COLUMNS[1].width} shrink-0">
			{@render statusCell()}
		</div>
	{:else}
		<div role="cell" class="{ENDPOINT_LEAD_COLUMNS[0].width} shrink-0">
			{@render statusCell()}
		</div>

		<div role="cell" class="min-w-0 flex-1 {ENDPOINT_LEAD_COLUMNS[1].width}">
			<div class="flex flex-wrap items-baseline gap-x-1 leading-5">
				<span class="font-mono text-xs wrap-anywhere text-muted-foreground">{dirLabel}</span>
				{#if leaf}
					<span class="font-mono text-sm font-medium break-all">
						<HighlightText text={leaf} {terms} />
					</span>
				{/if}
				{#if endpoint.param_count > 0}
					<span class="font-mono text-xs wrap-anywhere text-primary">
						?{endpoint.params.join('&')}
					</span>
				{/if}
				{#if endpoint.is_new}
					<NewBadge />
				{/if}
			</div>
			{@render badges(false)}
		</div>
	{/if}

	{#each shown as column (column.key)}
		<div
			role="cell"
			class="{column.width} min-w-0 shrink-0 {column.align === 'right' ? 'text-right' : ''}"
		>
			{#if column.key === 'host'}
				<button
					type="button"
					class="hit-24 block w-full text-left text-xs wrap-anywhere hover:text-primary"
					onclick={(e) => {
						e.stopPropagation();
						onFilter?.(filterToken('host', endpoint.host));
					}}
				>
					<HighlightText text={endpoint.host} {terms} />
				</button>
			{:else if column.key === 'kind'}
				<span class="flex h-5 items-center gap-1.5 text-xs text-muted-foreground">
					<ClassIcon class="size-3.5 shrink-0" />
					{ENDPOINT_CLASS_LABELS[endpoint.endpoint_class] ?? endpoint.endpoint_class}
				</span>
			{:else if column.key === 'params'}
				{#if endpoint.param_count === 0}
					<span class="text-xs text-muted-foreground">—</span>
				{:else}
					<div class="flex flex-wrap gap-1">
						{#each endpoint.params.slice(0, 3) as name (name)}
							<button
								type="button"
								class="hit-24 rounded bg-muted px-1 font-mono text-2xs hover:bg-muted/70"
								onclick={(e) => {
									e.stopPropagation();
									onFilter?.(filterToken('param', name));
								}}
							>
								{name}
							</button>
						{/each}
						{#if endpoint.params.length > 3}
							<span class="text-2xs text-muted-foreground">
								+{endpoint.params.length - 3}
							</span>
						{/if}
					</div>
					{#if endpoint.variants > 1}
						<Hint
							text="Seen with {endpoint.variants}{endpoint.more_variants
								? ' or more'
								: ''} distinct parameter values."
						>
							{#snippet child(props)}
								<span {...props} class="mt-0.5 block text-2xs text-muted-foreground">
									{endpoint.variants}{endpoint.more_variants ? '+' : ''} value sets
								</span>
							{/snippet}
						</Hint>
					{/if}
				{/if}
			{:else if column.key === 'title'}
				<span class="line-clamp-2 text-xs text-muted-foreground">
					{#if endpoint.title}
						<HighlightText text={endpoint.title} {terms} />
					{:else}
						—
					{/if}
				</span>
			{:else if column.key === 'tech'}
				<div class="flex flex-wrap items-center gap-1">
					{#each endpoint.tech.slice(0, 3) as name (name)}
						<TechIcon {name} class="size-4" />
					{/each}
					{#if endpoint.tech.length === 0}
						<span class="text-xs text-muted-foreground">—</span>
					{/if}
				</div>
			{:else if column.key === 'size'}
				<span class="text-xs tabular-nums text-muted-foreground">
					{formatBytes(endpoint.content_length)}
				</span>
			{:else if column.key === 'sources'}
				<SourceMarks sources={endpoint.sources} evidence={endpoint.evidence} />
			{:else if column.key === 'seen'}
				{#if endpoint.discovered_at}
					<Hint text={formatDateTime(endpoint.discovered_at)}>
						{#snippet child(props)}
							<span {...props} class="text-xs text-muted-foreground">
								{relativeTime(endpoint.discovered_at)}
							</span>
						{/snippet}
					</Hint>
				{:else}
					<span class="text-xs text-muted-foreground">—</span>
				{/if}
			{/if}
		</div>
	{/each}

	<div role="cell" class="{ACTIONS_PIN} {pinTone(active, focused)}">
		<div class={ACTIONS_BODY}>
			<Hint text="Copy URL">
				{#snippet child(props)}
					<Button
						{...props}
						aria-label="Copy URL"
						variant="ghost"
						size="icon"
						class="hidden size-7 sm:inline-flex"
						onclick={(e) => {
							e.stopPropagation();
							void writeClipboard(endpoint.url);
						}}
					>
						<Copy class="size-4" />
					</Button>
				{/snippet}
			</Hint>
			<Hint text="Open in a new tab">
				{#snippet child(props)}
					<Button
						{...props}
						aria-label="Open in a new tab"
						variant="ghost"
						size="icon"
						class="size-7"
						href={externalHref(endpoint.url)}
						target="_blank"
						rel="noopener noreferrer"
						onclick={(e) => e.stopPropagation()}
					>
						<ExternalLink class="size-4" />
					</Button>
				{/snippet}
			</Hint>
			{#if onFilter}
				<Hint text="Hide all {endpoint.path}">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="hidden size-7 transition-opacity {REVEAL} sm:inline-flex"
							aria-label="Hide all {endpoint.path}"
							onclick={(e) => {
								e.stopPropagation();
								onFilter?.(excludeToken('path', endpoint.path));
							}}
						>
							<EyeOff class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
		</div>
	</div>
</div>
