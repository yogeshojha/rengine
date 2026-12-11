<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import Search from '@lucide/svelte/icons/search';
	import X from '@lucide/svelte/icons/x';
	import CircleQuestionMark from '@lucide/svelte/icons/circle-question-mark';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Popover from '$lib/components/ui/popover';
	import * as Tooltip from '$lib/components/ui/tooltip';
	import { Button } from '$lib/components/ui/button';
	import { Kbd } from '$lib/components/ui/kbd';
	import { Separator } from '$lib/components/ui/separator';
	import { Spinner } from '$lib/components/ui/spinner';
	import type { Snippet } from 'svelte';
	import type { QuerySchemaStore } from '$lib/stores/query-schema.svelte';
	import { caretContext, lex, replaceRange, type QueryProblem } from '$lib/utilities/query-lexer';
	import type { QueryError, QueryLeads, QueryStarter } from '$lib/types/asset-query';
	import type { Facet } from '$lib/utilities/scan-insights';
	import QueryHighlight from './query-highlight.svelte';
	import QuerySuggestions from './query-suggestions.svelte';
	import QueryHelp from './query-help.svelte';
	import FindingsDialog from './findings-dialog.svelte';
	import { buildSuggestions, type Suggestion } from './suggest';
	import { keyTaken, topLayer } from '$lib/utilities/layers';

	interface Props {
		store: QuerySchemaStore;
		recentsKey: string;
		hint: string;
		value: string;
		facets: Record<string, Facet[]>;
		onChange: (value: string) => void;
		busy?: boolean;
		leadSet?: QueryLeads | null;
		total?: number | null;
		capped?: boolean;
		serverError?: QueryError | null;
		onReady?: (ready: boolean) => void;
		onSubmit?: () => void;
		actions?: Snippet;
		ref?: HTMLInputElement | null;
		placeholder?: string;
		countNoun?: string;
		countNounPlural?: string;
		/** answers the "/" shortcut; a bar in a hidden tab never does */
		active?: boolean;
	}

	let {
		store,
		recentsKey,
		hint,
		value,
		facets,
		onChange,
		busy = false,
		leadSet = null,
		total = null,
		capped = false,
		serverError = null,
		onReady,
		onSubmit,
		actions,
		ref = $bindable(null),
		placeholder = 'Search, or filter with',
		countNoun,
		countNounPlural,
		active = true
	}: Props = $props();

	const uid = $props.id();
	const RECENT_LIMIT = 6;
	const EXAMPLE_LIMIT = 6;
	const TEXT = 'font-mono text-sm leading-6';

	let focused = $state(false);
	let dismissed = $state(false);
	let helpOpen = $state(false);
	let findingsOpen = $state(false);
	let highlight = $state(-1);
	let caret = $state(0);
	let anchor = $state<HTMLElement | null>(null);
	let overlay = $state<HTMLElement | null>(null);
	let recents = $state<string[]>(readRecents());

	$effect(() => {
		const el = anchor;
		if (!el || store.loaded) return;
		const shown = new IntersectionObserver(
			(entries) => {
				if (!entries.some((e) => e.isIntersecting)) return;
				shown.disconnect();
				void store.load();
			},
			{ rootMargin: '100%' }
		);
		shown.observe(el);
		return () => shown.disconnect();
	});

	let schema = $derived(store.schema);
	let noun = $derived(schema.noun);
	let nounPlural = $derived(schema.noun_plural);
	let known = $derived((name: string) => store.byName.has(name));
	let lexed = $derived(lex(value, known));
	let problems = $derived.by<QueryProblem[]>(() => {
		if (!serverError) return lexed.problems;
		if (lexed.problems.some((p) => p.level === 'error')) return lexed.problems;
		return [
			...lexed.problems,
			{
				start: serverError.start,
				end: Math.max(serverError.end, serverError.start + 1),
				message: serverError.message,
				level: 'error' as const
			}
		];
	});
	let notice = $derived(
		problems.find((p) => p.level === 'error') ?? problems.find((p) => p.level === 'warning') ?? null
	);
	let noticeHint = $derived(notice?.level === 'error' ? (serverError?.hint ?? null) : null);
	let ready = $derived(!lexed.incomplete && !lexed.problems.some((p) => p.level === 'error'));
	let hasError = $derived(notice?.level === 'error');
	let countLabel = $derived.by(() => {
		if (!value.trim() || hasError || total == null || busy) return null;
		const n = capped ? `${formatCount(total)}+` : formatCount(total);
		return `${n} ${total === 1 && !capped ? (countNoun ?? noun) : (countNounPlural ?? nounPlural)}`;
	});

	$effect(() => onReady?.(ready));

	let context = $derived(focused ? caretContext(value, caret, known) : null);
	let suggestions = $derived(buildSuggestions(context, schema, facets, store.byName));
	let findings = $derived((leadSet?.leads ?? []).filter((lead) => lead.count > 0));
	let counted = $derived(findings.length > 0);
	let queryWord = $derived(findings.length === 1 ? 'query' : 'queries');
	let starters = $derived.by<QueryStarter[]>(() => {
		if (counted) return findings;
		const generic = schema.examples.filter((example) => example.generic);
		return generic.length ? generic : schema.examples;
	});
	let showStarters = $derived(!value.trim() && (recents.length > 0 || starters.length > 0));
	let open = $derived(focused && !dismissed && (showStarters || suggestions.length > 0));

	$effect(() => {
		void suggestions;
		highlight = -1;
	});

	function readRecents(): string[] {
		try {
			const raw = localStorage.getItem(recentsKey);
			const parsed = raw ? (JSON.parse(raw) as unknown) : [];
			return Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === 'string') : [];
		} catch {
			return [];
		}
	}

	function writeRecents(next: string[]) {
		recents = next;
		try {
			localStorage.setItem(recentsKey, JSON.stringify(next));
		} catch {
			// localStorage unavailable
		}
	}

	export function remember(query: string) {
		const trimmed = query.trim();
		if (!trimmed) return;
		writeRecents([trimmed, ...recents.filter((r) => r !== trimmed)].slice(0, RECENT_LIMIT));
	}

	function syncCaret() {
		caret = ref?.selectionStart ?? value.length;
		if (overlay && ref) overlay.scrollLeft = ref.scrollLeft;
	}

	function emit(next: string, caretAt: number) {
		onChange(next);
		dismissed = false;
		requestAnimationFrame(() => {
			ref?.focus();
			ref?.setSelectionRange(caretAt, caretAt);
			syncCaret();
		});
	}

	function pick(suggestion: Suggestion) {
		if (!context) return;
		const next = replaceRange(value, context.start, context.end, suggestion.insert);
		emit(next, context.start + suggestion.insert.length);
	}

	function setQuery(next: string) {
		emit(next, next.length);
	}

	function insertFragment(fragment: string) {
		const spaced = value && !value.endsWith(' ') ? `${value} ` : value;
		emit(spaced + fragment, spaced.length + fragment.length);
	}

	function openHelp() {
		dismissed = true;
		helpOpen = true;
	}

	function openFindings() {
		dismissed = true;
		findingsOpen = true;
	}

	function submit() {
		dismissed = true;
		onSubmit?.();
	}

	function focusShortcut(event: KeyboardEvent) {
		if (event.key !== '/' || !active || event.defaultPrevented) return;
		if (event.metaKey || event.ctrlKey || event.altKey) return;
		if (keyTaken(event.target) || topLayer() || !anchor?.getClientRects().length) return;
		event.preventDefault();
		ref?.focus();
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape') {
			if (open) {
				event.preventDefault();
				dismissed = true;
			} else if (value) {
				onChange('');
			}
			return;
		}
		if (event.key === '?' && !value) {
			event.preventDefault();
			openHelp();
			return;
		}
		const listing = open && !showStarters && suggestions.length > 0;
		if (event.key === 'Enter') {
			event.preventDefault();
			if (listing && highlight >= 0 && suggestions[highlight]) pick(suggestions[highlight]);
			else submit();
			return;
		}
		if (!listing) {
			if (event.key === 'ArrowDown' && !open) dismissed = false;
			return;
		}
		if (event.key === 'ArrowDown') {
			event.preventDefault();
			highlight = (highlight + 1) % suggestions.length;
		} else if (event.key === 'ArrowUp') {
			event.preventDefault();
			highlight = highlight <= 0 ? suggestions.length - 1 : highlight - 1;
		} else if (event.key === 'Tab') {
			event.preventDefault();
			pick(suggestions[Math.max(highlight, 0)]);
		}
	}
</script>

<svelte:window onkeydown={focusShortcut} />

<div bind:this={anchor} class="@container/query overflow-hidden rounded-t-xl border bg-card">
	<div
		class="flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 transition-colors sm:px-4 {focused
			? 'bg-card'
			: 'bg-muted/30'}"
	>
		<span
			class="flex size-8 shrink-0 items-center justify-center rounded-lg transition-colors {hasError
				? 'bg-destructive/10 text-destructive'
				: focused
					? 'bg-primary text-primary-foreground shadow-sm'
					: 'bg-background text-muted-foreground ring-1 ring-border'}"
		>
			{#if busy && !hasError}
				<Spinner class="size-4" />
			{:else}
				<Search class="size-4" />
			{/if}
		</span>

		<div class="relative min-w-40 flex-1 @max-md/query:basis-[calc(100%-2.75rem)]">
			<div
				bind:this={overlay}
				aria-hidden="true"
				class="pointer-events-none absolute inset-0 overflow-hidden px-0.5 whitespace-pre {TEXT}"
			>
				{#if value}
					<QueryHighlight source={value} tokens={lexed.tokens} {problems} overlay />
				{:else}
					<span class="font-sans text-muted-foreground"
						>{placeholder}
						<span class="font-mono text-muted-foreground">{hint}</span></span
					>
				{/if}
			</div>
			<input
				bind:this={ref}
				{value}
				type="text"
				role="combobox"
				aria-expanded={open}
				aria-controls="query-suggestions"
				aria-activedescendant={open && !showStarters && highlight >= 0
					? `query-option-${highlight}`
					: undefined}
				aria-label="Search {nounPlural}"
				aria-invalid={hasError}
				aria-describedby={notice ? `${uid}-notice` : undefined}
				autocomplete="off"
				autocapitalize="off"
				autocorrect="off"
				spellcheck={false}
				maxlength={schema.max_length}
				class="relative w-full bg-transparent px-0.5 text-transparent caret-primary outline-none selection:bg-primary/25 {TEXT}"
				oninput={(e) => {
					dismissed = false;
					onChange(e.currentTarget.value);
					syncCaret();
				}}
				onkeydown={onKeydown}
				onkeyup={syncCaret}
				onclick={syncCaret}
				onscroll={syncCaret}
				onselect={syncCaret}
				onfocus={() => {
					focused = true;
					dismissed = false;
					syncCaret();
				}}
				onblur={() => (focused = false)}
			/>
		</div>

		<div class="ml-auto flex shrink-0 items-center gap-1">
			{#if countLabel}
				<span class="px-1.5 text-xs text-muted-foreground tabular-nums @max-2xl/query:hidden"
					>{countLabel}</span
				>
			{/if}
			{#if value}
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<Button
								{...props}
								variant="ghost"
								size="icon-sm"
								class="text-muted-foreground"
								aria-label="Clear search"
								onclick={() => setQuery('')}
							>
								<X class="size-4" />
							</Button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content>Clear <Kbd>Esc</Kbd></Tooltip.Content>
				</Tooltip.Root>
			{:else if !focused}
				<Kbd class="max-sm:hidden">/</Kbd>
			{/if}
			<div class="mx-1 flex h-5 items-stretch max-sm:hidden">
				<Separator orientation="vertical" />
			</div>
			{#if counted}
				<Button
					variant="ghost"
					size="sm"
					class="gap-1.5 px-2 text-primary hover:bg-primary/10 hover:text-primary"
					aria-label="{findings.length} matched {queryWord}"
					onclick={openFindings}
				>
					<span class="tabular-nums">{findings.length}</span>
					<span class="@max-2xl/query:hidden">{queryWord}</span>
				</Button>
			{/if}
			{@render actions?.()}
			<Button
				variant="ghost"
				size="sm"
				class="gap-1.5 px-2 text-muted-foreground hover:text-foreground"
				aria-label="Search syntax reference"
				onclick={openHelp}
			>
				<CircleQuestionMark class="size-4" />
				<span class="@max-2xl/query:hidden">Syntax</span>
				{#if !value}<Kbd class="@max-2xl/query:hidden">?</Kbd>{/if}
			</Button>
		</div>
	</div>

	{#if notice}
		<div
			id="{uid}-notice"
			role="status"
			class="flex items-start gap-2 border-t px-4 py-1.5 text-xs {notice.level === 'error'
				? 'border-destructive/20 bg-destructive/5 text-destructive'
				: 'border-warning/20 bg-warning/5 text-warning'}"
		>
			<TriangleAlert class="mt-0.5 size-3.5 shrink-0" />
			<span>
				{notice.message}
				{#if noticeHint}<span class="text-muted-foreground">{noticeHint}</span>{/if}
			</span>
		</div>
	{/if}
</div>

<Popover.Root
	{open}
	onOpenChange={(next) => {
		if (!next) dismissed = true;
	}}
>
	<Popover.Content
		customAnchor={anchor}
		align="start"
		sideOffset={4}
		trapFocus={false}
		onOpenAutoFocus={(e) => e.preventDefault()}
		onCloseAutoFocus={(e) => e.preventDefault()}
		onmousedown={(e: MouseEvent) => e.preventDefault()}
		class="w-(--bits-popover-anchor-width) overflow-hidden p-0 shadow-lg"
	>
		<QuerySuggestions
			{noun}
			{nounPlural}
			{suggestions}
			active={highlight}
			{recents}
			examples={starters.slice(0, EXAMPLE_LIMIT)}
			{counted}
			{showStarters}
			moreCount={Math.max(findings.length - EXAMPLE_LIMIT, 0)}
			onShowAll={openFindings}
			onPick={pick}
			onQuery={setQuery}
			onForget={(query) => writeRecents(recents.filter((r) => r !== query))}
			onHover={(index) => (highlight = index)}
			onHelp={openHelp}
		/>
	</Popover.Content>
</Popover.Root>

<FindingsDialog
	open={findingsOpen}
	{leadSet}
	{noun}
	{nounPlural}
	groups={schema.example_groups}
	onOpenChange={(next) => (findingsOpen = next)}
	onQuery={setQuery}
/>

<QueryHelp
	open={helpOpen}
	{schema}
	onOpenChange={(next) => (helpOpen = next)}
	onInsert={insertFragment}
/>
