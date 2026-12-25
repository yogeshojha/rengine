<script lang="ts">
	import { tick, untrack } from 'svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import { toast } from 'svelte-sonner';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import * as Alert from '$lib/components/ui/alert';
	import * as Bubble from '$lib/components/ui/bubble';
	import * as Dialog from '$lib/components/ui/dialog';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import Hint from '$lib/components/hint.svelte';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';
	import NoteComposer from '$lib/components/notes/note-composer.svelte';
	import { DiscardGuard } from '$lib/utilities/discard-guard.svelte';
	import AskComposer from './ask-composer.svelte';
	import AskMessageView from './ask-message.svelte';
	import AskWaves from '$lib/components/ask/ask-waves.svelte';
	import AskOff from '$lib/components/ask/ask-off.svelte';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ListChecks from '@lucide/svelte/icons/list-checks';
	import FileSearch from '@lucide/svelte/icons/file-search';
	import MessageSquare from '@lucide/svelte/icons/message-square';
	import AskTrace from './ask-trace.svelte';
	import ThreadMenu from './thread-menu.svelte';
	import VerdictStrip from './verdict-strip.svelte';
	import { askApi, askBriefs, briefKey } from '$lib/api/ask';
	import { LONG_REQUEST_TIMEOUT_MS } from '$lib/api/client';
	import { Decision, MAX_STARTERS, MessageRole, NextStep, StreamEvent } from '$lib/config/ask';
	import { auth } from '$lib/stores/auth.svelte';
	import { SURFACE, type SurfaceDimension } from '$lib/config/surface';
	import { VULN_STATE_LABELS, VulnState } from '$lib/config/vulnerabilities';
	import type {
		AskBrief,
		AskMessage,
		AskStreamFrame,
		AskSubject,
		AskThread,
		AskTraceStep
	} from '$lib/types/ask';

	interface Props {
		subject: AskSubject;
		visible: boolean;
		loading?: boolean;
		queued?: string;
		onQueued?: () => void;
		onTriage?: (state: string) => void;
		onFileIssue?: () => void;
		onRescan?: () => void;
		onOpenEvidence?: () => void;
	}

	let {
		subject,
		visible,
		loading = false,
		queued = '',
		onQueued,
		onTriage,
		onFileIssue,
		onRescan,
		onOpenEvidence
	}: Props = $props();

	const NO_ANSWER = 'The response was interrupted. Try sending your question again.';
	const icons = [ListChecks, FileSearch, MessageSquare];
	let question = $state('');
	let viewport = $state<HTMLDivElement | null>(null);
	let viewportWidth = $state(0);
	let viewportHeight = $state(0);
	let follow = true;
	let lastScrollTop = 0;
	let lastWidth = 0;
	const drafts = new SvelteMap<string, string>();

	let brief = $state<AskBrief | null>(null);
	let briefLoading = $state(false);
	let threadsLoading = $state(false);
	let threads = $state<AskThread[]>([]);
	let active = $state<AskThread | null>(null);
	let messages = $state<AskMessage[]>([]);
	let loadingThread = $state(false);
	let pending = $state<string | null>(null);
	let draft = $state<{ text: string; trace: AskTraceStep[] } | null>(null);
	let error = $state('');
	let lastQuestion = $state('');
	let briefError = $state('');
	let loadFailure = $state<{ title: string; message: string; retry: () => void } | null>(null);

	function failLoad(title: string, e: unknown, retry: () => void) {
		loadFailure = { title, message: (e as Error).message, retry };
	}

	function retryLoad() {
		const retry = loadFailure?.retry;
		loadFailure = null;
		retry?.();
	}
	let noteBody = $state<string | null>(null);
	let confirmDelete = $state(false);
	let confirmClear = $state(false);
	let deleting = $state(false);
	let clearing = $state(false);
	let composer = $state<AskComposer | null>(null);
	let noteComposer = $state<ReturnType<typeof NoteComposer> | null>(null);
	const noteGuard = new DiscardGuard(
		() => noteComposer?.dirty() ?? false,
		() => (noteBody = null)
	);
	let loadedFor = $state('');
	let briefOf = '';
	let generation = 0;
	let subjectGeneration = 0;
	let pickGeneration = 0;
	let briefGeneration = 0;
	let controller: AbortController | null = null;
	let timer: ReturnType<typeof setTimeout> | null = null;

	let key = $derived(`${subject.targetId}:${subject.dimension}:${subject.key}:${subject.scanId}`);
	let heldKey = $derived(briefKey(subject));
	let empty = $derived(
		!messages.length && !pending && !loadingThread && !threadsLoading && !loadFailure
	);
	let canAsk = $derived(
		!!brief?.available &&
			!threadsLoading &&
			!loadingThread &&
			!briefLoading &&
			!loadFailure &&
			!briefError &&
			!clearing &&
			!deleting
	);
	let starters = $derived([...new Set(brief?.starters)].slice(0, MAX_STARTERS));
	let remaining = $derived(
		starters.filter(
			(starter) => !messages.some((m) => m.role === MessageRole.USER && m.text === starter)
		)
	);
	let draftText = $derived(draft ? draft.text.replace(/ ?\[(?:F|T|R)\d{1,3}\]/g, '') : '');
	let suggestion = $derived(
		messages.findLast((m) => m.role === MessageRole.ASSISTANT)?.suggestion ?? null
	);
	let noun = $derived(SURFACE[subject.dimension as SurfaceDimension].noun);
	let actions = $derived.by(() => {
		const out: { label: string; primary: boolean; run: () => void }[] = [];
		if (!suggestion || pending || error || !canAsk) return out;
		if (
			onTriage &&
			suggestion.decision === Decision.CONFIRMED &&
			subject.state !== VulnState.CONFIRMED
		) {
			out.push({
				label: `Mark ${VULN_STATE_LABELS[VulnState.CONFIRMED].toLowerCase()}`,
				primary: true,
				run: () => onTriage(VulnState.CONFIRMED)
			});
		}
		if (
			onTriage &&
			suggestion.decision === Decision.FALSE_POSITIVE &&
			subject.state !== VulnState.FALSE_POSITIVE
		) {
			out.push({
				label: `Mark ${VULN_STATE_LABELS[VulnState.FALSE_POSITIVE].toLowerCase()}`,
				primary: true,
				run: () => onTriage(VulnState.FALSE_POSITIVE)
			});
		}
		if (onFileIssue && suggestion.next === NextStep.FILE_ISSUE) {
			out.push({ label: 'File issue', primary: !out.length, run: onFileIssue });
		}
		if (onRescan && suggestion.next === NextStep.RESCAN) {
			out.push({ label: 'Rescan', primary: !out.length, run: onRescan });
		}
		return out;
	});

	$effect(() => {
		if (!visible || !subject.key || loadedFor === key) return;
		loadedFor = key;
		untrack(() => void load());
	});

	$effect(() => {
		if (!visible || !subject.key) return;
		void heldKey;
		untrack(() => void loadBrief());
	});

	function trackScroll() {
		if (!viewport || !visible || viewport.scrollTop === lastScrollTop) return;
		// Text reflows during a resize, which can clamp scrollTop before the resize observer runs.
		if (follow && viewport.clientWidth !== lastWidth) return;
		lastScrollTop = viewport.scrollTop;
		follow = viewport.scrollHeight - viewport.clientHeight - lastScrollTop < 60;
	}

	$effect(() => {
		if (!visible || !viewportWidth || !viewportHeight) return;
		void messages.length;
		void pending;
		void error;
		void draft?.text;
		void draft?.trace.length;
		void loadingThread;
		void loadFailure;
		void threadsLoading;
		void tick().then(() => {
			if (!viewport || !visible || !follow) return;
			// A streamed chunk can arrive before the browser fires the scroll event.
			if (viewport.scrollTop < lastScrollTop) trackScroll();
			if (!follow) return;
			viewport.scrollTop = empty && !error && !loadFailure ? 0 : viewport.scrollHeight;
			lastScrollTop = viewport.scrollTop;
			lastWidth = viewport.clientWidth;
		});
	});

	$effect(() => {
		if (!visible || !queued || threadsLoading || loadingThread || briefLoading) return;
		if (!canAsk) {
			if (briefError || loadFailure || brief?.available === false) onQueued?.();
			return;
		}
		const starter = queued;
		onQueued?.();
		if (pending) {
			toast.info('Wait for the current answer or select Stop.');
			return;
		}
		untrack(() => void send(starter));
	});

	$effect(() => () => cancel());

	function stop() {
		const text = pending;
		cancel();
		if (text && !question.trim()) question = text;
		composer?.focus();
	}

	function changeThread(thread: AskThread | null) {
		const old = active?.id ?? '';
		if (question && (!active || threads.some((t) => t.id === active?.id)))
			drafts.set(old, question);
		else drafts.delete(old);
		loadFailure = null;
		active = thread;
		question = drafts.get(thread?.id ?? '') ?? '';
		error = '';
		lastQuestion = '';
		follow = true;
		lastScrollTop = 0;
		messages = [];
	}

	function cancel() {
		generation += 1;
		controller?.abort();
		controller = null;
		if (timer) clearTimeout(timer);
		timer = null;
		pending = null;
		draft = null;
	}

	async function load() {
		cancel();
		const mine = ++subjectGeneration;
		pickGeneration += 1;
		threadsLoading = true;
		loadingThread = false;
		error = '';
		loadFailure = null;
		threads = [];
		active = null;
		messages = [];
		try {
			const found = await askApi.threads(subject);
			if (mine !== subjectGeneration) return;
			threads = found;
			if (found.length) void pick(found[0]);
		} catch (e) {
			if (mine === subjectGeneration) failLoad('Threads not loaded', e, () => void load());
		} finally {
			if (mine === subjectGeneration) threadsLoading = false;
		}
	}

	async function loadBrief() {
		const mine = ++briefGeneration;
		briefError = '';
		if (briefOf !== key) {
			briefOf = key;
			brief = null;
		}
		const held = askBriefs.peek(subject);
		if (held) {
			brief = held;
			briefLoading = false;
			return;
		}
		briefLoading = true;
		try {
			const found = await askBriefs.get(subject);
			if (mine === briefGeneration) brief = found;
		} catch (e) {
			if (mine === briefGeneration) briefError = (e as Error).message;
		} finally {
			if (mine === briefGeneration) briefLoading = false;
		}
	}

	async function pick(thread: AskThread) {
		const mine = ++pickGeneration;
		changeThread(thread);
		loadingThread = true;
		try {
			const detail = await askApi.thread(thread.id);
			if (mine !== pickGeneration) return;
			messages = detail.messages;
			active = detail.thread;
		} catch (e) {
			if (mine === pickGeneration) failLoad('Thread not loaded', e, () => void pick(thread));
		} finally {
			if (mine === pickGeneration) loadingThread = false;
		}
	}

	function startNew() {
		cancel();
		pickGeneration += 1;
		loadingThread = false;
		changeThread(null);
		void tick().then(() => composer?.focus());
	}

	async function removeThread() {
		if (!active || deleting) return;
		const id = active.id;
		deleting = true;
		try {
			await askApi.deleteThread(id);
			threads = threads.filter((t) => t.id !== id);
			drafts.delete(id);
			startNew();
			confirmDelete = false;
		} catch (e) {
			toast.error((e as Error).message);
		} finally {
			deleting = false;
		}
	}

	async function clearHistory() {
		if (clearing) return;
		clearing = true;
		try {
			const { deleted } = await askApi.deleteThreads(subject);
			threads = [];
			drafts.clear();
			startNew();
			confirmClear = false;
			toast.success(`${deleted} ${deleted === 1 ? 'thread' : 'threads'} removed`);
		} catch (e) {
			toast.error((e as Error).message);
		} finally {
			clearing = false;
		}
	}

	async function send(starter?: string) {
		const text = starter ?? question.trim();
		if (!text || pending || !canAsk) return;
		// Lock before creating a thread. A second click must not create another one.
		pending = text;
		draft = { text: '', trace: [] };
		follow = true;
		lastScrollTop = 0;
		if (!starter) question = '';
		error = '';
		lastQuestion = text;
		const mine = ++generation;
		let settled = false;
		try {
			if (!active) {
				const created = await askApi.createThread(subject.projectId, {
					target_id: subject.targetId,
					dimension: subject.dimension,
					asset_key: subject.key
				});
				if (mine !== generation) {
					// Stop or closing the sheet interrupted creation before the first message.
					void askApi.deleteThread(created.id).catch(() => {});
					return;
				}
				threads = [created, ...threads];
				active = created;
				drafts.delete('');
			}
			const thread = active;
			if (visible && window.matchMedia('(pointer: fine)').matches) composer?.focus();
			controller = new AbortController();
			const own = controller;
			timer = setTimeout(() => own.abort(), LONG_REQUEST_TIMEOUT_MS);
			await askApi.ask(
				thread.id,
				{ text, scan_id: subject.scanId },
				(frame) => {
					if (mine !== generation || settled) return;
					if (frame.event === StreamEvent.DONE || frame.event === StreamEvent.ERROR) settled = true;
					onFrame(frame);
				},
				own.signal
			);
			if (mine === generation && !settled) {
				error = NO_ANSWER;
			}
		} catch (e) {
			if (mine !== generation || settled) return;
			error = (e as Error).name === 'AbortError' ? NO_ANSWER : (e as Error).message;
		} finally {
			if (mine === generation) {
				if (timer) clearTimeout(timer);
				timer = null;
				controller = null;
				if (error && !question.trim()) question = text;
				pending = null;
				draft = null;
			}
		}
	}

	function onFrame(frame: AskStreamFrame) {
		if (!draft) return;
		switch (frame.event) {
			case StreamEvent.TRACE: {
				const { index, ...step } = frame.data;
				const trace = [...draft.trace];
				trace[index] = step;
				draft = { ...draft, trace };
				break;
			}
			case StreamEvent.DELTA:
				draft = { ...draft, text: draft.text + frame.data.text };
				break;
			case StreamEvent.DONE:
				messages = [...messages, frame.data.question, frame.data.answer];
				active = frame.data.thread;
				threads = [active, ...threads.filter((t) => t.id !== frame.data.thread.id)];
				break;
			case StreamEvent.ERROR:
				error = frame.data.message;
				break;
		}
	}
</script>

{#if loadedFor === key}
	{#if threads.length}
		<div
			class="flex shrink-0 items-center justify-between gap-2 border-b px-3 py-1.5 sm:px-5"
			inert={!!pending || deleting || clearing}
		>
			<div class="min-w-0">
				<ThreadMenu
					{threads}
					{active}
					{noun}
					onPick={(t) => {
						cancel();
						void pick(t);
					}}
					onNew={startNew}
					onClear={() => (confirmClear = true)}
				/>
			</div>
			{#if active}
				<div class="flex shrink-0 items-center gap-1">
					<Button
						variant="ghost"
						size="sm"
						class="h-7 gap-1.5 px-2 text-xs"
						onclick={startNew}
						aria-label="New thread"
					>
						<Plus />
						New
					</Button>
					<Hint text="Delete thread">
						{#snippet child(props)}
							<Button
								{...props}
								variant="ghost"
								size="icon"
								class="size-7 text-muted-foreground"
								onclick={() => (confirmDelete = true)}
								aria-label="Delete thread"
							>
								<Trash2 />
							</Button>
						{/snippet}
					</Hint>
				</div>
			{/if}
		</div>
	{/if}
	<div
		bind:this={viewport}
		bind:clientWidth={viewportWidth}
		bind:clientHeight={viewportHeight}
		onscroll={trackScroll}
		class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-5 [overflow-anchor:none] sm:px-5"
	>
		{#if empty}
			<div
				class="relative isolate -mx-4 flex min-h-22 items-center overflow-hidden bg-linear-to-b from-primary/10 to-transparent to-95% px-4 sm:-mx-5 sm:px-5"
			>
				<AskWaves compact />
				<div class="pointer-events-none relative">
					<h2 class="text-lg font-semibold tracking-tight sm:text-xl">Ask about this {noun}</h2>
					<p class="mt-1 text-xs text-muted-foreground">Based on saved scan results</p>
				</div>
			</div>
		{:else}
			<div class="h-3"></div>
		{/if}
		<VerdictStrip
			{subject}
			{brief}
			loading={briefLoading || loading}
			compact={!empty}
			{onOpenEvidence}
		/>
		<div class="flex min-w-0 flex-col gap-5 pt-5">
			{#if briefError}
				<AskOff reason="Evidence not loaded" detail={briefError} onRetry={() => void loadBrief()} />
			{:else if brief && !brief.available}
				<AskOff
					reason={brief.off_reason ?? 'AI is unavailable'}
					admin={auth.user?.is_superuser ?? false}
				/>
			{/if}

			{#if loadingThread || threadsLoading}
				<div class="flex flex-col gap-3">
					<Skeleton class="h-9 w-3/5 self-end" />
					<Skeleton class="h-4 w-full" />
					<Skeleton class="h-4 w-11/12" />
					<Skeleton class="h-4 w-2/3" />
				</div>
			{:else}
				{#if empty && canAsk && starters.length}
					<section aria-label="Suggested questions">
						<h3 class="mb-3 text-sm font-semibold">Suggested questions</h3>
						<div class="divide-y overflow-hidden rounded-xl border bg-muted/35">
							{#each starters as starter, i (starter)}
								{@const Icon = icons[i]}
								<button
									type="button"
									class="group flex min-h-14 w-full items-center gap-3 px-3 py-3 text-left text-sm font-medium transition-colors hover:bg-accent/60 focus-visible:bg-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring sm:px-4"
									onclick={() => void send(starter)}
								>
									<span
										class="grid size-8 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"
										><Icon class="size-4" /></span
									>
									<span class="min-w-0 flex-1 wrap-anywhere">{starter}</span>
									<ArrowRight
										class="size-4 shrink-0 text-muted-foreground group-hover:text-primary"
									/>
								</button>
							{/each}
						</div>
					</section>
				{/if}
				<div class="contents" role="log" aria-live="polite">
					{#each messages as message (message.id)}
						<AskMessageView
							scanId={subject.scanId}
							{message}
							request={subject.request ?? null}
							response={subject.response ?? null}
							{onOpenEvidence}
							onSave={(text) => (noteBody = text)}
						/>
					{/each}
				</div>
			{/if}

			{#if pending}
				<Bubble.Root align="end" variant="muted" class="max-w-[85%] self-end">
					<Bubble.Content class="whitespace-pre-wrap wrap-anywhere">{pending}</Bubble.Content>
				</Bubble.Root>
			{/if}

			{#if draft}
				<div class="flex flex-col gap-3">
					{#if draft.trace.length}
						<AskTrace steps={draft.trace} live />
					{/if}
					{#if draftText}
						<p class="m-0 text-sm leading-relaxed whitespace-pre-wrap wrap-anywhere">{draftText}</p>
					{:else}
						<div class="flex flex-col gap-2">
							<Skeleton class="h-4 w-full" />
							<Skeleton class="h-4 w-4/5" />
						</div>
					{/if}
				</div>
			{/if}

			{#if actions.length}
				<div class="flex flex-wrap items-center gap-2">
					<span class="mr-1 text-2xs tracking-wide text-muted-foreground uppercase">Suggested</span>
					{#each actions as action (action.label)}
						<Button
							size="sm"
							variant={action.primary ? 'default' : 'outline'}
							class="h-7 text-xs"
							onclick={action.run}>{action.label}</Button
						>
					{/each}
				</div>
			{/if}
			{#if canAsk && messages.length && !pending && !error && remaining.length}
				<details class="group/questions">
					<summary
						class="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-md text-xs font-medium text-primary hover:underline"
					>
						<MessageSquare class="size-3.5" /> More questions
						<ChevronDown class="size-3.5 group-open/questions:rotate-180" />
					</summary>
					<div class="mt-2 divide-y rounded-xl border bg-muted/35">
						{#each remaining as starter (starter)}
							<button
								type="button"
								onclick={() => void send(starter)}
								class="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-sm wrap-anywhere hover:text-primary"
							>
								{starter}<ArrowRight class="size-4 shrink-0" />
							</button>
						{/each}
					</div>
				</details>
			{/if}
			{#if loadFailure}
				<Alert.Root variant="destructive">
					<Alert.Title>{loadFailure.title}</Alert.Title>
					<Alert.Description>
						<span>{loadFailure.message}</span>
						<Button variant="outline" size="sm" class="mt-2 w-fit" onclick={retryLoad}>Retry</Button
						>
					</Alert.Description>
				</Alert.Root>
			{/if}

			{#if error}
				<Alert.Root variant="destructive">
					<Alert.Title>No answer</Alert.Title>
					<Alert.Description>
						<span>{error}</span>
						{#if lastQuestion && canAsk && question.trim() === lastQuestion}
							<Button variant="outline" size="sm" class="mt-2 w-fit" onclick={() => void send()}
								>Retry</Button
							>
						{/if}
					</Alert.Description>
				</Alert.Root>
			{/if}
		</div>
	</div>

	{#if brief?.available}
		<div class="min-w-0 shrink-0 bg-card px-4 pt-2 pb-4 sm:px-5 [@media(max-height:480px)]:pb-2">
			<AskComposer
				bind:this={composer}
				bind:text={question}
				scope={subject.label}
				placeholder="Ask about this {noun}…"
				disabled={!canAsk}
				busy={!!pending}
				onSend={() => void send()}
				onStop={stop}
			/>
		</div>
	{/if}
{/if}

<ConfirmDialog
	bind:open={confirmDelete}
	title="Delete thread"
	description="The thread and its messages are removed."
	confirmLabel="Delete"
	loadingLabel="Deleting"
	loading={deleting}
	destructive
	onOpenChange={(o) => (confirmDelete = o)}
	onConfirm={() => void removeThread()}
/>

<ConfirmDialog
	bind:open={confirmClear}
	title="Clear history"
	description="Every thread on this {noun} and its messages are removed."
	confirmLabel="Clear"
	loadingLabel="Clearing"
	loading={clearing}
	destructive
	onOpenChange={(o) => (confirmClear = o)}
	onConfirm={() => void clearHistory()}
/>

<Dialog.Root
	bind:open={
		() => noteBody !== null,
		(next) => {
			if (!next) noteGuard.close();
		}
	}
>
	<Dialog.Content size="md" class="gap-0 p-0">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>Save to notes</Dialog.Title>
		</Dialog.Header>
		{#if noteBody !== null}
			<div class="px-6 py-5">
				<NoteComposer
					bind:this={noteComposer}
					anchor={{
						targetId: subject.targetId,
						scanId: subject.scanId,
						dimension: subject.dimension,
						assetKey: subject.key,
						assetLabel: subject.label
					}}
					initialBody={noteBody}
					autofocus
					onSaved={() => {
						noteBody = null;
						toast.success('Note saved');
					}}
					onCancel={() => (noteBody = null)}
				/>
			</div>
		{/if}
	</Dialog.Content>
</Dialog.Root>

<UnsavedChangesDialog
	open={noteGuard.asking}
	onOpenChange={(next) => (noteGuard.asking = next)}
	onConfirm={noteGuard.discard}
/>
