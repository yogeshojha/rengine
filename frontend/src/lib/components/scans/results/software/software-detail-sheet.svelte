<script lang="ts">
	import { untrack } from 'svelte';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import Flame from '@lucide/svelte/icons/flame';
	import Gauge from '@lucide/svelte/icons/gauge';
	import Info from '@lucide/svelte/icons/info';
	import MapPin from '@lucide/svelte/icons/map-pin';
	import SearchCheck from '@lucide/svelte/icons/search-check';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import TextAlignStart from '@lucide/svelte/icons/text-align-start';
	import * as Sheet from '$lib/components/ui/sheet';
	import * as Tabs from '$lib/components/ui/tabs';
	import { Badge } from '$lib/components/ui/badge';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import CopyButton from '$lib/components/copy-button.svelte';
	import Hint from '$lib/components/hint.svelte';
	import * as Tooltip from '$lib/components/ui/tooltip';
	import { SHEET_ASK_TAB, SHEET_HEAD, sheetStep } from '../sheet';
	import AskTab from '../vulnerabilities/ask/ask-tab.svelte';
	import AskStarters from '../vulnerabilities/ask/ask-starters.svelte';
	import SheetTop from '../sheet-top.svelte';
	import SheetBar from '../sheet-bar.svelte';
	import SeverityMark from '../vulnerabilities/severity-mark.svelte';
	import NotesButton from '$lib/components/notes/notes-button.svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import EvidenceMark from '$lib/components/evidence-mark.svelte';
	import { Button } from '$lib/components/ui/button';
	import { EVIDENCE_HELP } from '$lib/config/evidence';
	import { Feature } from '$lib/config/features';
	import { ROUTES } from '$lib/config/routes';
	import { epssLabel } from '$lib/config/threat-intel';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import TechIcon from '../tech-icon.svelte';
	import { formatShortDate, relativeTimeLong } from '$lib/utilities/dates';
	import { plural } from '$lib/utilities/strings';
	import { bracketed } from '$lib/utilities/net';
	import { may } from '$lib/utilities/features';
	import {
		CAVEAT_HELP,
		CONFIDENCE_HELP,
		CONFIDENCE_VARIANT,
		RANGE_SOURCE_HELP,
		RangeSource,
		nvdUrl
	} from '$lib/config/software';
	import type { SoftwareCve } from '$lib/types/software';
	import type { AskSubject } from '$lib/types/ask';

	interface Props {
		row: SoftwareCve | null;
		projectId: string;
		open: boolean;
		onOpenChange: (open: boolean) => void;
		index?: number;
		pageOffset?: number;
		total?: number;
		capped?: boolean;
		onStep?: (dir: -1 | 1) => void;
		/** where focus goes when the sheet closes; the table hands it to its cursor row */
		onCloseAutoFocus?: (e: Event) => void;
	}

	let {
		row,
		projectId,
		open,
		onOpenChange,
		index = 0,
		pageOffset = 0,
		total = 0,
		capped = false,
		onStep,
		onCloseAutoFocus
	}: Props = $props();

	const DT = 'text-2xs tracking-wide text-muted-foreground uppercase';
	const SOFTWARE = SURFACE[SurfaceDimension.SOFTWARE];
	let epss = $derived(row?.epss_score == null ? null : epssLabel(row.epss_score));
	let location = $derived(row ? (row.host ?? row.ip ?? '') : '');
	let contentEl = $state<HTMLElement | null>(null);
	let tab = $state('overview');
	let queued = $state('');
	let shownFor = '';
	let askSubject = $derived<AskSubject | null>(
		row?.fingerprint && projectId && may(Feature.AI)
			? {
					dimension: SurfaceDimension.SOFTWARE,
					key: row.fingerprint,
					fixedIn: row.fixed_in,
					targetId: row.target_id,
					scanId: row.scan_id,
					projectId,
					label: location ? `${row.cve} on ${bracketed(location)}` : row.cve
				}
			: null
	);

	$effect.pre(() => {
		const shown = open && row ? row.id : '';
		if (shown === shownFor) return;
		shownFor = shown;
		untrack(() => {
			tab = 'overview';
			queued = '';
		});
	});

	function ask(question: string) {
		queued = question;
		tab = 'ask';
	}
</script>

<svelte:window onkeydown={(e) => sheetStep(e, open, onStep)} />

<Sheet.Root {open} {onOpenChange}>
	<Sheet.Content
		size="lg"
		bind:ref={contentEl}
		side="right"
		tabindex={-1}
		class="flex flex-col gap-0 p-0 outline-none"
		onOpenAutoFocus={(e) => {
			e.preventDefault();
			contentEl?.focus();
		}}
		{onCloseAutoFocus}
	>
		{#if row}
			<Sheet.Header class={SHEET_HEAD}>
				<SheetTop noun={SOFTWARE.noun} {index} {pageOffset} {total} {capped} {onStep}>
					<SeverityMark severity={row.severity} />
					{#if row.cvss_score != null}
						<span class="text-xs text-muted-foreground tabular-nums"
							>CVSS {row.cvss_score.toFixed(1)}</span
						>
					{/if}
					{#if row.is_kev}
						<Badge variant="destructive" class="font-normal">Known exploited</Badge>
					{/if}
					{#if row.kev_ransomware}
						<Badge variant="destructive" class="font-normal">Ransomware</Badge>
					{/if}
				</SheetTop>
				<div class="flex min-w-0 items-center gap-1">
					<Sheet.Title class="min-w-0 truncate font-mono text-base font-medium"
						>{row.cve}</Sheet.Title
					>
					<CopyButton value={row.cve} />
					<Tooltip.Root>
						<Tooltip.Trigger>
							{#snippet child({ props })}
								<Button
									{...props}
									variant="ghost"
									size="icon-sm"
									class="size-7 shrink-0"
									href={nvdUrl(row.cve)}
									target="_blank"
									rel="noreferrer noopener"
									aria-label="Open {row.cve} on NVD"
								>
									<ExternalLink class="size-3.5 text-muted-foreground" />
								</Button>
							{/snippet}
						</Tooltip.Trigger>
						<Tooltip.Content>Open on NVD</Tooltip.Content>
					</Tooltip.Root>
				</div>
				<Sheet.Description
					class={[
						'flex min-w-0 items-center gap-1.5',
						tab === 'ask' && '[@media(max-height:540px)]:hidden'
					]}
				>
					<TechIcon name={row.name} class="size-3.5 shrink-0" />
					<span class="truncate">{row.name} {row.version}</span>
					{#if location}
						<Hint text={location}>
							{#snippet child(props)}
								<span {...props} class="min-w-0 truncate font-mono text-xs">
									· {bracketed(location)}
								</span>
							{/snippet}
						</Hint>
					{/if}
				</Sheet.Description>
			</Sheet.Header>

			<SheetBar compact={tab === 'ask'}>
				{#if row.fingerprint}
					<NotesButton
						anchor={{
							targetId: row.target_id,
							scanId: row.scan_id,
							dimension: SurfaceDimension.SOFTWARE,
							assetKey: row.fingerprint,
							assetLabel: location ? `${row.cve} on ${bracketed(location)}` : row.cve
						}}
						class="h-8"
					/>
				{/if}
				<Button variant="outline" size="sm" href={ROUTES.cve(row.cve)}>Open CVE exposure</Button>
			</SheetBar>

			<Tabs.Root bind:value={tab} class="flex min-h-0 flex-1 flex-col gap-0">
				{#if askSubject}
					<Tabs.List
						variant="line"
						class="w-full shrink-0 justify-start border-b border-border px-2"
					>
						<Tabs.Trigger value="overview" class="flex-none px-3 text-xs">Overview</Tabs.Trigger>
						<Tabs.Trigger value="ask" class="flex-none px-3 text-xs {SHEET_ASK_TAB}">
							<Sparkles class="size-3.5" />
							Ask
						</Tabs.Trigger>
					</Tabs.List>
				{/if}
				<Tabs.Content value="ask" class="m-0 flex min-h-0 flex-col p-0">
					{#if open && askSubject}
						{#key row.id}
							<AskTab
								visible={tab === 'ask'}
								subject={askSubject}
								{queued}
								onQueued={() => (queued = '')}
							/>
						{/key}
					{/if}
				</Tabs.Content>
				<ScrollArea class={tab === 'ask' ? 'hidden' : 'min-h-0 flex-1'}>
					<Tabs.Content value="overview" class="m-0 flex flex-col gap-6 px-5 py-4">
						{#if tab === 'overview' && askSubject}
							<AskStarters subject={askSubject} onAsk={ask} />
						{/if}
						<div class="rounded-lg border border-border/60 bg-muted/30 px-3 py-2 text-xs">
							<div class="flex items-start gap-2">
								<Info class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
								<p class="text-muted-foreground">
									Inferred from the reported version against {row.range_source ===
									RangeSource.RECORD
										? 'the CVE record'
										: 'the NVD corpus'}. No request was sent.
								</p>
							</div>
						</div>

						<section class="flex flex-col gap-2">
							<SectionHead icon={SOFTWARE.icon} title="Software" />
							<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
								<dt class={DT}>Reported as</dt>
								<dd class="flex items-center gap-1.5">
									<TechIcon name={row.name} class="size-3.5 shrink-0" />
									{row.name}
									<span class="text-muted-foreground">{row.version}</span>
								</dd>
								<dt class={DT}>NVD product</dt>
								<dd class="font-mono text-xs">{row.vendor}:{row.product}</dd>
								<dt class={DT}>CPE</dt>
								<dd class="flex items-start gap-1.5 font-mono text-2xs break-all">
									{row.cpe}
									<CopyButton value={row.cpe} />
								</dd>
								<dt class={DT}>Version from</dt>
								<dd class="flex flex-col">
									{row.version_source_label}
									{#if row.version_check}
										<span class="font-mono text-xs text-muted-foreground">{row.version_check}</span>
									{/if}
								</dd>
								<dt class={DT}>Affected versions from</dt>
								<dd class="flex flex-col">
									{row.range_source_label}
									{#if row.range_source === RangeSource.RECORD}
										<span class="text-xs text-muted-foreground">
											{RANGE_SOURCE_HELP[row.range_source]}
										</span>
									{/if}
								</dd>
								{#if row.fixed_in}
									<dt class={DT}>Fixed in</dt>
									<dd>
										{row.name}
										{row.fixed_in}
										{#if row.fixed_in_assets}
											<span class="text-muted-foreground">
												· {plural(row.fixed_in_assets, 'asset')} on the same target
											</span>
										{/if}
									</dd>
								{/if}
							</dl>
						</section>

						<section class="flex flex-col gap-2">
							<SectionHead icon={SearchCheck} title="Evidence" />
							<EvidenceMark evidence={row.evidence} size="md" hint={false} />
							<p class="text-xs text-muted-foreground">{EVIDENCE_HELP[row.evidence] ?? ''}</p>
						</section>

						<section class="flex flex-col gap-2">
							<SectionHead icon={Gauge} title="Confidence" />
							<div class="flex flex-wrap items-center gap-1.5">
								<Badge variant={CONFIDENCE_VARIANT[row.confidence] ?? 'outline'}>
									{row.confidence_label}
								</Badge>
							</div>
							<p class="text-xs text-muted-foreground">{CONFIDENCE_HELP[row.confidence] ?? ''}</p>
							{#if row.caveats.length}
								<ul class="flex flex-col gap-2 pt-1">
									{#each row.caveats as caveat (caveat.kind)}
										<li class="flex flex-col gap-0.5">
											<span class="text-sm">{caveat.label}</span>
											<span class="text-xs text-muted-foreground">
												{CAVEAT_HELP[caveat.kind] ?? ''}
											</span>
										</li>
									{/each}
								</ul>
							{/if}
						</section>

						<section class="flex flex-col gap-2">
							<SectionHead icon={Flame} title="Exploitation" />
							<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
								<dt class={DT}>EPSS</dt>
								<dd>
									{#if epss != null}
										<span class="tabular-nums">{epss}</span>
										<span class="text-xs text-muted-foreground">in the next 30 days</span>
									{:else}
										<span class="text-muted-foreground">Not scored</span>
									{/if}
								</dd>
								<dt class={DT}>Rank</dt>
								<dd class="tabular-nums">{row.exploit_score}</dd>
								{#if row.kev_due_date}
									<dt class={DT}>CISA due</dt>
									<dd>{formatShortDate(row.kev_due_date, true)}</dd>
								{/if}
							</dl>
						</section>

						<section class="flex flex-col gap-2">
							<SectionHead icon={MapPin} title="Location" />
							<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
								<dt class={DT}>Asset</dt>
								<dd class="font-mono text-xs break-all">
									{bracketed(location)}{#if row.port}<span class="text-muted-foreground"
											>:{row.port}</span
										>{/if}
								</dd>
								{#if row.url}
									<dt class={DT}>URL</dt>
									<dd class="font-mono text-xs break-all">{row.url}</dd>
								{/if}
								{#if row.target_value}
									<dt class={DT}>Target</dt>
									<dd>{row.target_value}</dd>
								{/if}
								<dt class={DT}>Seen</dt>
								<dd>{relativeTimeLong(row.discovered_at)}</dd>
							</dl>
						</section>

						{#if row.description}
							<section class="flex flex-col gap-2">
								<SectionHead icon={TextAlignStart} title="NVD description" />
								<p class="text-sm leading-relaxed text-muted-foreground">{row.description}</p>
							</section>
						{/if}
					</Tabs.Content>
				</ScrollArea>
			</Tabs.Root>
		{/if}
	</Sheet.Content>
</Sheet.Root>
