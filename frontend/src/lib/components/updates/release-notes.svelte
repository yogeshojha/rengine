<script lang="ts">
	import CodeBlock from '$lib/components/code-block.svelte';
	import { externalHref } from '$lib/utilities/links';
	import { parseNotes, type NoteInline } from '$lib/utilities/release-notes';

	let { notes }: { notes: string } = $props();

	const blocks = $derived(parseNotes(notes));

	const INDENT = ['', 'ml-4', 'ml-8'] as const;
</script>

{#snippet inline(runs: NoteInline[])}
	{#each runs as run, i (i)}
		{#if run.kind === 'code'}
			<code class="rounded bg-muted px-1 py-0.5 font-mono text-xs">{run.text}</code>
		{:else if run.kind === 'strong'}
			<strong class="font-semibold">{run.text}</strong>
		{:else if run.kind === 'link' && externalHref(run.href)}
			<a
				href={externalHref(run.href)}
				target="_blank"
				rel="noopener noreferrer"
				class="text-primary hover:text-primary/80">{run.text}</a
			>
		{:else}
			{run.text}
		{/if}
	{/each}
{/snippet}

<div class="flex min-w-0 flex-col gap-2 text-sm leading-5 wrap-anywhere">
	{#each blocks as block, i (i)}
		{#if block.kind === 'heading'}
			<h5 class="pt-1 text-xs font-semibold text-muted-foreground first:pt-0">
				{@render inline(block.inline)}
			</h5>
		{:else if block.kind === 'list'}
			<ul class="flex list-disc flex-col gap-1 pl-5 marker:text-muted-foreground">
				{#each block.items as item, j (j)}
					<li class={INDENT[item.depth]}>{@render inline(item.inline)}</li>
				{/each}
			</ul>
		{:else if block.kind === 'code'}
			<CodeBlock code={block.text} />
		{:else}
			<p>{@render inline(block.inline)}</p>
		{/if}
	{/each}
</div>
