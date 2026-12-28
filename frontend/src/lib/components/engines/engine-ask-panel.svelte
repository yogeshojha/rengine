<script lang="ts">
	import { tick } from 'svelte';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Check from '@lucide/svelte/icons/check';
	import CircleAlert from '@lucide/svelte/icons/circle-alert';
	import Plus from '@lucide/svelte/icons/plus';
	import Radar from '@lucide/svelte/icons/radar';
	import EyeOff from '@lucide/svelte/icons/eye-off';
	import CircleHelp from '@lucide/svelte/icons/circle-help';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { Button } from '$lib/components/ui/button';
	import { Badge } from '$lib/components/ui/badge';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import AskWaves from '$lib/components/ask/ask-waves.svelte';
	import AnswerBody from '$lib/components/ask/answer-body.svelte';
	import EstateComposer from '$lib/components/ask/estate-composer.svelte';
	import { MessageRole } from '$lib/config/ask';
	import type { EngineChange } from '$lib/types/ask';
	import type { EngineCatalog } from '$lib/types/scan-engine';
	import { plural } from '$lib/utilities/strings';
	import { applyEngineChanges, type EngineDraft } from '$lib/utilities/engine-yaml';
	import { groupChanges } from './engine-changes';
	import type { Applied, EngineAsk, EngineMessage } from './engine-ask.svelte';

	let {
		ask,
		source = $bindable(),
		current,
		catalog,
		blocked
	}: {
		ask: EngineAsk;
		source: string;
		current: EngineDraft | null;
		catalog: EngineCatalog | null;
		blocked: string | null;
	} = $props();

	const starters = [
		{ icon: Radar, text: 'Enable port scanning on the top 1,000 ports.' },
		{ icon: EyeOff, text: 'Build a passive engine that sends no traffic to the target.' },
		{ icon: CircleHelp, text: 'Which stages run when the target is an IP range?' }
	];
	const NOT_APPLIED = 'Changes not applied. Fix the YAML errors and ask again.';

	let composer = $state<EstateComposer>();
	let viewport = $state<HTMLElement | null>(null);
	const started = $derived(Boolean(ask.messages.length || ask.busy));

	$effect(() => {
		if (!viewport || !started) return;
		void [ask.messages.length, ask.streaming, ask.steps.length];
		const target = viewport;
		void tick().then(() => (target.scrollTop = target.scrollHeight));
	});

	function apply(changes: EngineChange[]): Applied | null {
		const after = applyEngineChanges(source, changes);
		if (after === null) {
			ask.error = NOT_APPLIED;
			return null;
		}
		const applied = { before: source, after };
		source = after;
		return applied;
	}

	async function send(text: string) {
		if (!current || blocked) return;
		await ask.send(text, current, apply);
		await tick();
		composer?.focus();
	}

	function stop() {
		composer?.fill(ask.cancel());
	}

	function undo(message: EngineMessage) {
		if (!message.applied || message.applied.after !== source) return;
		source = message.applied.before;
		ask.update(message.id, { reverted: true });
	}

	function reapply(message: EngineMessage) {
		const applied = apply(message.changes);
		if (applied) ask.update(message.id, { applied, reverted: false });
	}

	async function reset() {
		ask.reset();
		await tick();
		composer?.focus();
	}
</script>

{#snippet prompt()}
	<div class="ask-composer @container/ask">
		<EstateComposer
			bind:this={composer}
			busy={ask.busy}
			hero={!started}
			modes={false}
			disabled={Boolean(blocked)}
			placeholder={started ? 'Ask for another change' : 'Describe a change or ask about a stage'}
			onSend={send}
			onStop={stop}
		/>
	</div>
	{#if blocked}
		<p class="mt-2 text-xs text-muted-foreground">{blocked}</p>
	{/if}
	{#if ask.error}
		<p role="alert" class="mt-2 text-sm text-destructive">{ask.error}</p>
	{/if}
{/snippet}

{#snippet bubble(text: string)}
	<p
		class="ask-rise ml-auto max-w-[88%] rounded-2xl rounded-br-md bg-muted px-4 py-2.5 text-sm leading-6 whitespace-pre-wrap wrap-anywhere"
	>
		{text}
	</p>
{/snippet}

{#snippet card(message: EngineMessage)}
	{@const groups = groupChanges(message.changes, catalog)}
	{@const live = message.applied && !message.reverted}
	<section class="overflow-hidden rounded-xl border bg-card text-sm" aria-label="Draft changes">
		<header
			class="flex flex-wrap items-center justify-between gap-2 border-b bg-muted/30 px-4 py-2"
		>
			<h3 class="font-medium">{plural(message.changes.length, 'change')}</h3>
			<div class="flex items-center gap-2">
				{#if live}
					<Badge variant="success"><Check />In draft</Badge>
					{#if message.applied?.after === source}
						<Button variant="ghost" size="sm" disabled={ask.busy} onclick={() => undo(message)}>
							<Undo2 class="size-3.5" />Undo
						</Button>
					{/if}
				{:else}
					<Badge variant="outline">{message.reverted ? 'Reverted' : 'Not applied'}</Badge>
					<Button
						variant="ghost"
						size="sm"
						disabled={ask.busy || Boolean(blocked)}
						onclick={() => reapply(message)}
					>
						Apply
					</Button>
				{/if}
			</div>
		</header>
		<ul class="max-h-80 divide-y overflow-y-auto">
			{#each groups as group (group.key)}
				<li class="space-y-1.5 px-4 py-2.5">
					<div class="flex items-center justify-between gap-2">
						<span class="font-medium">{group.title}</span>
						{#if group.state}
							<Badge variant={group.state === 'on' ? 'success' : 'outline'}>
								{group.state === 'on' ? 'Enabled' : 'Disabled'}
							</Badge>
						{/if}
					</div>
					{#each group.rows as row (row.key)}
						<div class="grid grid-cols-[minmax(0,9rem)_minmax(0,1fr)] gap-x-3 text-xs">
							<span class="text-muted-foreground">{row.label}</span>
							<span class="wrap-anywhere">
								<span class="text-muted-foreground line-through">{row.before}</span>
								<ArrowRight class="mx-1 inline size-3 text-muted-foreground" aria-label="to" />
								{row.after}
							</span>
						</div>
					{/each}
				</li>
			{/each}
		</ul>
	</section>
{/snippet}

<section
	class="flex h-full min-h-0 min-w-0 flex-1 flex-col bg-background"
	aria-label="Engine conversation"
>
	{#if started}
		<header class="flex items-center justify-end px-4 py-2">
			<Button size="sm" variant="outline" onclick={reset} disabled={ask.busy}>
				<Plus /> New conversation
			</Button>
		</header>
	{/if}
	<ScrollArea bind:viewportRef={viewport} class="min-h-0 flex-1">
		{#if !started}
			<div class="mx-auto flex w-full max-w-xl flex-col gap-5 overflow-hidden px-5 py-8 sm:px-7">
				<header class="relative isolate space-y-1">
					<AskWaves compact />
					<h2 class="flex items-center gap-2 pr-10 text-xl font-semibold tracking-tight">
						<Sparkles class="size-5 text-primary" /> Ask AI
					</h2>
					<p class="text-sm text-muted-foreground">Changes go to the unsaved draft.</p>
				</header>
				{@render prompt()}
				<div class="space-y-1">
					{#each starters as starter (starter.text)}
						<Button
							variant="ghost"
							class="h-auto w-full justify-start gap-2.5 px-2 py-2.5 text-left text-sm font-normal whitespace-normal"
							disabled={Boolean(blocked)}
							onclick={() => composer?.fill(starter.text)}
						>
							<starter.icon class="size-4 shrink-0 text-muted-foreground" />
							{starter.text}
							<ArrowUpRight class="ml-auto size-3.5 shrink-0 text-muted-foreground" />
						</Button>
					{/each}
				</div>
			</div>
		{:else}
			<div
				class="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-5"
				role="log"
				aria-label="Messages"
				aria-live="polite"
			>
				{#each ask.messages as message (message.id)}
					{#if message.role === MessageRole.USER}
						{@render bubble(message.text)}
					{:else}
						<div class="space-y-3">
							{#if message.changes.length}
								{@render card(message)}
							{/if}
							{#if message.text}
								<AnswerBody text={message.text} />
							{/if}
						</div>
					{/if}
				{/each}
				{#if ask.busy}
					{@render bubble(ask.question)}
					<div class="space-y-2">
						{#if ask.steps.length}
							<ul class="space-y-1 text-xs text-muted-foreground">
								{#each ask.steps as step (step.index)}
									<li class="flex items-center gap-1.5">
										{#if step.ok}
											<Check class="size-3.5 text-primary" />
										{:else}
											<CircleAlert class="size-3.5" />
										{/if}
										{step.label}
									</li>
								{/each}
							</ul>
						{/if}
						{#if ask.streaming}
							<AnswerBody text={ask.streaming} />
						{:else}
							<span class="ask-shimmer text-sm text-muted-foreground" role="status">Thinking</span>
						{/if}
					</div>
				{/if}
			</div>
		{/if}
	</ScrollArea>
	{#if started}
		<div class="mx-auto w-full max-w-2xl px-4 pt-2 pb-4">
			{@render prompt()}
		</div>
	{/if}
</section>
