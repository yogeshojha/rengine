<script lang="ts">
	import ArrowUpRight from '@lucide/svelte/icons/arrow-up-right';
	import Check from '@lucide/svelte/icons/check';
	import Globe from '@lucide/svelte/icons/globe';
	import FileBadge from '@lucide/svelte/icons/file-badge';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Spinner } from '$lib/components/ui/spinner';
	import { Textarea } from '$lib/components/ui/textarea';
	import AskWaves from '$lib/components/ask/ask-waves.svelte';
	import { PROVIDER_LABELS } from '$lib/config/ai';
	import { MAX_QUESTION_CHARS } from '$lib/config/ask';
	import { withEngineDetails, type EngineDraft } from '$lib/utilities/engine-yaml';
	import type { EngineAsk } from './engine-ask.svelte';

	let {
		ask,
		source = $bindable(),
		current,
		saving,
		disabled
	}: {
		ask: EngineAsk;
		source: string;
		current: EngineDraft | null;
		disabled: boolean;
		saving: boolean;
	} = $props();

	const examples = [
		{
			icon: Globe,
			label: 'Web inventory',
			text: 'Review changes to the web inventory in production.'
		},
		{
			icon: FileBadge,
			label: 'Certificate expiry',
			text: 'Track certificate expiry dates for public services.'
		}
	];
	const fields = [
		{ key: 'name', label: 'Name' },
		{ key: 'description', label: 'Description' }
	] as const;
	let input = $state<HTMLTextAreaElement | null>(null);
	const suggestion = $derived(ask.text.trim() === ask.submitted ? ask.details : null);
	const matches = $derived(
		suggestion && current && fields.every(({ key }) => current[key] === suggestion[key])
	);
	const undoable = $derived(ask.applied?.after === source);

	function apply() {
		if (disabled || !current || !suggestion || matches) return;
		const after = withEngineDetails(source, suggestion);
		if (!after) {
			ask.error = 'Name or description cannot be updated. Check the YAML.';
			return;
		}
		ask.applied = { before: source, after };
		source = after;
		ask.error = '';
	}

	function undo() {
		if (!ask.applied || !undoable || disabled) return;
		source = ask.applied.before;
		ask.applied = null;
	}
</script>

<ScrollArea class="h-full min-w-0 flex-1 bg-background">
	<div class="mx-auto flex w-full max-w-xl flex-col gap-5 overflow-hidden px-5 py-8 sm:px-7">
		<header class="relative isolate">
			<AskWaves compact />
			<h2 class="flex items-center gap-2 pr-10 text-lg font-semibold tracking-tight">
				<Sparkles class="size-4 text-primary" /> Engine details
			</h2>
		</header>

		<form
			class="space-y-2"
			onsubmit={(event) => {
				event.preventDefault();
				void ask.suggest();
			}}
		>
			<div class="ask-composer rounded-xl border bg-card shadow-xs focus-within:border-ring">
				<Textarea
					bind:ref={input}
					bind:value={ask.text}
					disabled={Boolean(ask.request)}
					maxlength={MAX_QUESTION_CHARS}
					aria-label="Inventory goal"
					aria-describedby="ask-destination"
					placeholder="Describe the inventory to review…"
					class="max-h-48 min-h-24 resize-none border-0 bg-transparent px-4 py-3 shadow-none focus-visible:ring-0 dark:bg-transparent"
					oninput={() => (ask.error = '')}
					onkeydown={(event) => {
						if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
							event.preventDefault();
							void ask.suggest();
						}
					}}
				/>
				<div class="flex flex-wrap items-center justify-between gap-2 px-3 pb-3">
					{#if ask.request}
						<span role="status" class="flex items-center gap-2 text-xs text-muted-foreground"
							><Spinner /> Preparing suggestion</span
						>
						<Button size="sm" type="button" variant="outline" onclick={() => ask.cancel()}
							>Cancel</Button
						>
					{:else}
						<span class="mr-auto pl-1 text-xs text-muted-foreground">Name and description only</span
						>
						<Button
							class="ml-auto"
							size="sm"
							type="submit"
							disabled={!ask.text.trim() || !!suggestion}
						>
							<Sparkles class="size-3.5" />{ask.details ? 'Update suggestion' : 'Suggest details'}
						</Button>
					{/if}
				</div>
			</div>
			<p id="ask-destination" class="px-1 text-xs leading-5 wrap-anywhere text-muted-foreground">
				Only the prompt is sent to {PROVIDER_LABELS[ask.provider] ?? ask.provider} · {ask.model}.
			</p>
		</form>

		{#if ask.error}
			<p role="alert" class="text-sm text-destructive">{ask.error}</p>
		{/if}
		{#if undoable}
			<div
				class="flex items-center justify-between gap-2 rounded-lg border bg-card px-3 py-2 text-sm"
			>
				<span class="flex items-center gap-2" role="status"
					><Check class="size-4 text-primary" />Applied to draft</span
				>
				<Button variant="ghost" size="sm" {disabled} onclick={undo}
					><Undo2 class="size-3.5" />Undo</Button
				>
			</div>
		{/if}
		{#if suggestion && !ask.request && !saving}
			{#if !current || disabled}
				<p class="text-sm text-muted-foreground" role="status">
					Resolve editor errors before applying details.
				</p>
			{:else if !matches}
				<section class="space-y-3" aria-label="Suggested changes">
					<h3 class="text-sm font-medium">Suggested changes</h3>
					<div class="divide-y rounded-xl border bg-card">
						{#each fields as field (field.key)}
							{#if current[field.key] !== suggestion[field.key]}
								<div class="space-y-1 px-4 py-3 text-sm wrap-anywhere">
									<h4 class="mb-2 text-xs font-medium text-muted-foreground">{field.label}</h4>
									<p class="text-muted-foreground">
										<span class="sr-only">Current </span><s>{current[field.key] || 'None'}</s>
									</p>
									<p><span class="sr-only">Suggested </span>{suggestion[field.key]}</p>
								</div>
							{/if}
						{/each}
					</div>
					<div class="flex flex-wrap justify-end gap-2">
						<Button variant="ghost" size="sm" onclick={() => input?.focus()}>Edit prompt</Button>
						<Button size="sm" onclick={apply}><Check class="size-3.5" />Apply to draft</Button>
					</div>
				</section>
			{:else if !undoable}
				<p role="status" class="text-sm text-muted-foreground">The draft matches the suggestion.</p>
			{/if}
		{:else if !ask.request && !ask.text.trim()}
			<section class="space-y-2">
				<h3 class="text-xs font-medium text-muted-foreground">Examples</h3>
				<div class="flex flex-wrap gap-2">
					{#each examples as example (example.label)}
						<Button
							variant="outline"
							size="sm"
							onclick={() => {
								ask.text = example.text;
								ask.error = '';
								input?.focus();
							}}
						>
							<example.icon class="size-3.5 text-muted-foreground" />{example.label}<ArrowUpRight
								class="size-3 text-muted-foreground"
							/>
						</Button>
					{/each}
				</div>
			</section>
		{/if}
	</div>
</ScrollArea>
