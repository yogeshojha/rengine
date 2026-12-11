<script lang="ts">
	import { Spinner } from '$lib/components/ui/spinner/index.js';
	import { CHECK_DOT, type CheckState } from './status';

	interface Props {
		check?: CheckState;
		dot?: string;
		label: string;
		busy?: boolean;
		busyLabel?: string;
		muted?: boolean;
	}

	let {
		check = 'untested',
		dot,
		label,
		busy = false,
		busyLabel = '',
		muted = false
	}: Props = $props();
</script>

<span class="inline-flex items-center gap-2 text-sm">
	{#if busy}
		<Spinner class="size-3" />
		<span class="text-muted-foreground">{busyLabel}</span>
	{:else}
		<span class="flex h-5 items-center">
			<span class="size-2 shrink-0 rounded-full {dot ?? CHECK_DOT[check]}" aria-hidden="true"
			></span>
		</span>
		<span class={muted ? 'text-muted-foreground' : ''}>{label}</span>
	{/if}
</span>
