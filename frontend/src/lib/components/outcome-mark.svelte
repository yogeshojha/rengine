<script lang="ts" module>
	export type Outcome = 'done' | 'failed' | 'hollow' | 'quiet' | 'info' | 'warning' | 'live';

	const DOT: Record<Exclude<Outcome, 'failed'>, string> = {
		done: 'bg-success',
		hollow: 'border border-muted-foreground',
		quiet: 'bg-muted-foreground/50',
		info: 'bg-info',
		warning: 'bg-warning',
		live: 'bg-primary'
	};
</script>

<script lang="ts">
	import XIcon from '@lucide/svelte/icons/x';

	interface Props {
		outcome: Outcome;
		label?: string | null;
	}

	let { outcome, label = null }: Props = $props();
</script>

<span class="flex h-5 w-3 shrink-0 items-center justify-center">
	{#if outcome === 'failed'}
		<XIcon class="size-3 text-destructive" aria-label={label ?? 'Failed'} />
	{:else if label}
		<span class="size-1.5 rounded-full {DOT[outcome]}" role="img" aria-label={label}></span>
	{:else}
		<span class="size-1.5 rounded-full {DOT[outcome]}" aria-hidden="true"></span>
	{/if}
</span>
