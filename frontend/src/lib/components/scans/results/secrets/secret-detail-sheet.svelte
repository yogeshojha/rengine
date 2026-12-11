<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import Globe from '@lucide/svelte/icons/globe';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Braces from '@lucide/svelte/icons/braces';
	import Eye from '@lucide/svelte/icons/eye';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import KeyRound from '@lucide/svelte/icons/key-round';
	import FileCode from '@lucide/svelte/icons/file-code';
	import Info from '@lucide/svelte/icons/info';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Sheet from '$lib/components/ui/sheet';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import SectionHead from '$lib/components/section-head.svelte';
	import CodeBlock from '$lib/components/code-block.svelte';
	import Hint from '$lib/components/hint.svelte';
	import { SHEET_HEAD, sheetStep } from '../sheet';
	import SheetTop from '../sheet-top.svelte';
	import SheetBar from '../sheet-bar.svelte';
	import NotesButton from '$lib/components/notes/notes-button.svelte';
	import { relativeTimeLong } from '$lib/utilities/dates';
	import { quoted } from '$lib/utilities/query-lexer';
	import { MASK } from '$lib/constants';
	import { contextLang, metaLabel } from '$lib/utilities/secrets';
	import { ROUTES } from '$lib/config/routes';
	import { SURFACE, SurfaceDimension } from '$lib/config/surface';
	import { STATE_BADGE, STATE_LABELS, SOURCE_LABELS } from '$lib/config/secrets';
	import { SECRETS_MASKED } from '$lib/config/features';
	import type { SecretDetail } from '$lib/types/secret';

	interface Props {
		scanId: string;
		row: SecretDetail | null;
		failed?: boolean;
		onRetry?: () => void;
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
		scanId,
		row,
		failed = false,
		onRetry,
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
	const WEB = SURFACE[SurfaceDimension.WEB_ASSETS];
	const SEC = SURFACE[SurfaceDimension.SECRETS];

	const MASK_PREFIX = 4;

	let contentEl = $state<HTMLElement | null>(null);
	let revealedId = $state<string | null>(null);

	let withheld = $derived(!!row?.values_masked);
	let revealed = $derived(!!row && !withheld && revealedId === row.id);
	let masked = $derived.by(() => {
		if (withheld) return MASK;
		const line = (row?.value ?? '').split('\n')[0];
		return `${line.slice(0, Math.min(MASK_PREFIX, Math.floor(line.length / 4)))}${MASK}`;
	});
	let shownContext = $derived(
		row?.context && !revealed && !withheld
			? row.context.split(row.value).join(masked)
			: (row?.context ?? '')
	);

	let lang = $derived(contextLang(row?.context));
	let assetHref = $derived(
		row
			? ROUTES.results(WEB.tab, scanId || null, { [WEB.queryParam]: `name=${quoted(row.host)}` })
			: ''
	);
	let claims = $derived.by(() => {
		const meta = row?.meta ?? {};
		return Object.entries(meta).filter(([, v]) => v !== null && v !== undefined && v !== '');
	});
	let sightingsCount = $derived(
		row && row.sightings_truncated
			? `${row.sightings_shown.length} of ${formatCount(row.sightings)}`
			: row && row.sightings > 1
				? formatCount(row.sightings)
				: null
	);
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
				<SheetTop noun={SEC.noun} {index} {pageOffset} {total} {capped} {onStep}>
					<Badge variant={STATE_BADGE[row.state] ?? 'outline'} class="font-normal">
						{STATE_LABELS[row.state] ?? row.state}
					</Badge>
					{#if row.vendor}<span class="text-xs text-muted-foreground">{row.vendor}</span>{/if}
				</SheetTop>
				<Sheet.Title class="min-w-0 truncate text-base font-medium">{row.kind_label}</Sheet.Title>
				<Sheet.Description class="font-mono text-xs break-all">{row.url}</Sheet.Description>
			</Sheet.Header>

			<SheetBar>
				<NotesButton
					anchor={{
						targetId: row.target_id,
						scanId: row.scan_id,
						dimension: SurfaceDimension.SECRETS,
						assetKey: row.fingerprint,
						assetLabel: `${row.kind_label} on ${row.host}`
					}}
					class="h-8"
				/>
				<Button variant="outline" size="sm" href={assetHref}>
					Open web asset <ArrowUpRight class="size-3.5" />
				</Button>
			</SheetBar>

			<ScrollArea class="min-h-0 flex-1">
				<div class="flex flex-col gap-6 px-5 py-4">
					{#if failed}
						<div class="flex items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5">
							<span class="flex items-center gap-2 text-sm">
								<TriangleAlert class="size-4 shrink-0 text-warning" /> Secret not loaded
							</span>
							<Button variant="outline" size="sm" onclick={() => onRetry?.()}>Retry</Button>
						</div>
					{/if}
					<section class="flex flex-col gap-2.5">
						<div class="flex items-center justify-between gap-2">
							<SectionHead icon={KeyRound} title="Value" />
							{#if withheld}
								<Hint text={SECRETS_MASKED}>
									{#snippet child(props)}
										<span {...props} class="inline-flex">
											<Button
												variant="outline"
												size="sm"
												disabled
												aria-label="Reveal. {SECRETS_MASKED}"
											>
												<Eye class="size-3.5" /> Reveal
											</Button>
										</span>
									{/snippet}
								</Hint>
							{:else}
								<Button
									variant="outline"
									size="sm"
									onclick={() => (revealedId = revealed ? null : (row?.id ?? null))}
								>
									{#if revealed}
										<EyeOff class="size-3.5" /> Hide
									{:else}
										<Eye class="size-3.5" /> Reveal
									{/if}
								</Button>
							{/if}
						</div>
						{#if withheld}
							<p class="text-xs text-muted-foreground">{SECRETS_MASKED}</p>
						{/if}
						{#if revealed}
							<CodeBlock
								code={row.value}
								lang="text"
								label="Value"
								numbers={false}
								wrap={true}
								maxLines={12}
							/>
						{:else}
							<div class="rounded-lg border px-3.5 py-2.5 font-mono text-xs break-all">
								{masked}
							</div>
						{/if}
					</section>

					{#if claims.length}
						<section class="flex flex-col gap-2.5">
							<SectionHead icon={Braces} title="Decoded" />
							<dl class="overflow-hidden rounded-lg border text-sm">
								{#each claims as [key, value], i (key)}
									<div class="flex items-baseline gap-4 px-3.5 py-2 {i > 0 ? 'border-t' : ''}">
										<dt class="w-24 shrink-0 text-xs text-muted-foreground">{metaLabel(key)}</dt>
										<dd class="min-w-0 flex-1 font-mono text-xs break-all">
											{typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value)}
										</dd>
									</div>
								{/each}
							</dl>
						</section>
					{/if}

					{#if row.context}
						<section class="flex flex-col gap-2.5">
							<SectionHead icon={FileCode} title="Context" />
							<CodeBlock
								code={shownContext}
								{lang}
								label={row.source_label}
								maxLines={8}
								maxHeight="24rem"
								wrap={false}
								numbers={false}
								marks={[revealed ? row.value : masked]}
							/>
						</section>
					{/if}

					<section class="flex flex-col gap-2">
						<SectionHead icon={Eye} title="Sightings" count={sightingsCount} />
						{#if row.sightings_shown.length}
							<ul class="flex flex-col divide-y divide-border/60 rounded-lg border">
								{#each row.sightings_shown as s (s.id)}
									<li class="flex items-start gap-2 px-3 py-2">
										<span class="flex h-4 shrink-0 items-center"
											><Globe class="size-3.5 text-muted-foreground" /></span
										>
										<div class="flex min-w-0 flex-col">
											<span class="font-mono text-xs break-all">{s.url}</span>
											<span class="text-2xs text-muted-foreground">
												{SOURCE_LABELS[s.source] ?? s.source_label}
											</span>
										</div>
									</li>
								{/each}
							</ul>
						{:else}
							<div class="flex items-start gap-2 rounded-lg border px-3 py-2">
								<span class="flex h-4 shrink-0 items-center"
									><Globe class="size-3.5 text-muted-foreground" /></span
								>
								<div class="flex min-w-0 flex-col">
									<span class="font-mono text-xs break-all">{row.url}</span>
									<span class="text-2xs text-muted-foreground">{row.source_label}</span>
								</div>
							</div>
						{/if}
					</section>

					<section class="flex flex-col gap-2">
						<SectionHead icon={Info} title="Detail" />
						<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
							<dt class={DT}>Family</dt>
							<dd>{row.group_label}</dd>
							{#if row.target_value}
								<dt class={DT}>Target</dt>
								<dd>{row.target_value}</dd>
							{/if}
							{#if row.hosts > 1}
								<dt class={DT}>Web assets</dt>
								<dd>{formatCount(row.hosts)}</dd>
							{/if}
							<dt class={DT}>Read from</dt>
							<dd>{row.source_label}</dd>
							<dt class={DT}>Seen</dt>
							<dd>{relativeTimeLong(row.discovered_at)}</dd>
						</dl>
					</section>
				</div>
			</ScrollArea>
		{/if}
	</Sheet.Content>
</Sheet.Root>
