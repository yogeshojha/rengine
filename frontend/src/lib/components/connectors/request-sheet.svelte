<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import RadarIcon from '@lucide/svelte/icons/radar';
	import EyeOffIcon from '@lucide/svelte/icons/eye-off';
	import ListTreeIcon from '@lucide/svelte/icons/list-tree';
	import ExternalLinkIcon from '@lucide/svelte/icons/external-link';
	import * as Sheet from '$lib/components/ui/sheet';
	import { Button } from '$lib/components/ui/button';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import SectionHead from '$lib/components/section-head.svelte';
	import CopyButton from '$lib/components/copy-button.svelte';
	import CodeBlock from '$lib/components/code-block.svelte';
	import StatusMark from '$lib/components/scans/results/endpoints/status-mark.svelte';
	import ProxySend from '$lib/components/scans/results/endpoints/proxy-send.svelte';
	import RequestNotices from './request-notices.svelte';
	import { connectors } from '$lib/stores/connectors.svelte';
	import {
		CANDIDATE_STATE_LABELS,
		NOTICE_HELP,
		SOURCE_TOOL_LABELS,
		changesState,
		type ActionKind
	} from '$lib/config/connectors';
	import { formatDateTime, relativeTime } from '$lib/utilities/dates';
	import { externalHref } from '$lib/utilities/links';
	import type { Candidate, Connector, HandoffResult } from '$lib/types/connector';

	interface Props {
		row: Candidate | null;
		connector: Connector;
		endpointsHref: string | null;
		onClose: () => void;
		onSend: (kind: ActionKind) => Promise<HandoffResult | null> | null;
		onScan: (row: Candidate) => void;
		onIgnore: (row: Candidate) => void;
	}

	let { row, connector, endpointsHref, onClose, onSend, onScan, onIgnore }: Props = $props();

	const LABEL = 'text-2xs tracking-wide text-muted-foreground uppercase';
</script>

<Sheet.Root
	open={row !== null}
	onOpenChange={(v) => {
		if (!v) onClose();
	}}
>
	<Sheet.Content
		size="lg"
		side="right"
		class="flex flex-col gap-0 p-0"
		onOpenAutoFocus={(e) => e.preventDefault()}
	>
		{#if row}
			<Sheet.Header class="gap-2 border-b px-5 py-4 pr-12">
				<Sheet.Title class="flex min-w-0 flex-wrap items-baseline gap-x-2.5 font-mono text-sm">
					<span class="shrink-0 {changesState(row.methods) ? '' : 'text-muted-foreground'}">
						{row.methods.join(' ') || 'GET'}
					</span>
					<span class="min-w-0 break-all">{row.path}</span>
				</Sheet.Title>
				<div class="flex min-w-0 items-start gap-2">
					<span class="min-w-0 font-mono text-xs leading-6 break-all text-muted-foreground">
						{row.url}
					</span>
					<span class="flex h-6 shrink-0 items-center">
						<CopyButton value={row.url} label="Copy URL" class="shrink-0" />
					</span>
				</div>
			</Sheet.Header>

			<ScrollArea class="min-h-0 flex-1">
				<div class="flex flex-col gap-6 px-5 py-5">
					{#if row.notices.length}
						<ul class="flex flex-col gap-2">
							{#each row.notices as notice (notice)}
								<li class="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-sm">
									<RequestNotices notices={[notice]} size="sm" hints={false} />
									{#if NOTICE_HELP[notice]}
										<span class="text-muted-foreground">{NOTICE_HELP[notice]}</span>
									{/if}
								</li>
							{/each}
						</ul>
					{/if}

					<dl class="grid grid-cols-2 gap-x-6 gap-y-4 text-sm sm:grid-cols-4">
						<div>
							<dt class={LABEL}>Status</dt>
							<dd class="mt-1"><StatusMark status={row.status_code} probed /></dd>
						</div>
						<div>
							<dt class={LABEL}>Requests</dt>
							<dd class="mt-1 tabular-nums">{formatCount(row.hits)}</dd>
						</div>
						<div>
							<dt class={LABEL}>Source</dt>
							<dd class="mt-1">{SOURCE_TOOL_LABELS[row.source_tool] ?? row.source_tool}</dd>
						</div>
						<div>
							<dt class={LABEL}>Session</dt>
							<dd class="mt-1">{row.authenticated ? 'Present' : 'None'}</dd>
						</div>
						<div>
							<dt class={LABEL}>First seen</dt>
							<dd class="mt-1">{relativeTime(row.first_seen_at)}</dd>
							<dd class="text-xs text-muted-foreground">{formatDateTime(row.first_seen_at)}</dd>
						</div>
						<div>
							<dt class={LABEL}>Last seen</dt>
							<dd class="mt-1">{relativeTime(row.last_seen_at)}</dd>
							<dd class="text-xs text-muted-foreground">{formatDateTime(row.last_seen_at)}</dd>
						</div>
						<div>
							<dt class={LABEL}>Scans</dt>
							<dd class="mt-1">{row.known ? 'Recorded' : 'Not recorded'}</dd>
						</div>
						<div>
							<dt class={LABEL}>State</dt>
							<dd class="mt-1">{CANDIDATE_STATE_LABELS[row.state]}</dd>
						</div>
					</dl>

					{#if row.params.length}
						<div class="flex flex-col gap-2">
							<SectionHead title="Parameters" count={row.param_count} />
							<div class="flex flex-wrap gap-1.5">
								{#each row.params as param (param)}
									<code class="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">{param}</code>
								{/each}
							</div>
						</div>
					{/if}

					{#if row.request_sample}
						<div class="flex flex-col gap-2">
							<SectionHead title="Request" />
							<CodeBlock code={row.request_sample} lang="http" maxLines={24} />
						</div>
					{/if}
				</div>
			</ScrollArea>

			<Sheet.Footer
				class="flex-row flex-wrap items-center justify-between gap-2 border-t px-5 py-3"
			>
				<div class="flex items-center gap-1">
					{#if endpointsHref}
						<Button variant="ghost" size="sm" href={endpointsHref}>
							<ListTreeIcon class="size-3.5" /> Endpoints
						</Button>
					{/if}
					<Button
						variant="ghost"
						size="sm"
						href={externalHref(row.url)}
						target="_blank"
						rel="noopener noreferrer"
					>
						<ExternalLinkIcon class="size-3.5" /> Open
					</Button>
				</div>
				<div class="flex items-center gap-2">
					<GrantedControl feature={Feature.TRIAGE}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								variant="outline"
								size="sm"
								disabled={denied}
								onclick={() => onIgnore(row)}
							>
								<EyeOffIcon class="size-3.5" /> Ignore
							</Button>
						{/snippet}
					</GrantedControl>
					<GrantedControl feature={Feature.SCANS}>
						{#snippet children({ denied, props })}
							<Button
								{...props}
								variant="outline"
								size="sm"
								disabled={denied}
								onclick={() => onScan(row)}
							>
								<RadarIcon class="size-3.5" /> Scan
							</Button>
						{/snippet}
					</GrantedControl>
					{#if !connector.paused}
						<ProxySend
							connectors={[connector]}
							catalog={connectors.catalog}
							class="h-8"
							onSend={(_id, kind) => onSend(kind)}
						/>
					{/if}
				</div>
			</Sheet.Footer>
		{/if}
	</Sheet.Content>
</Sheet.Root>
