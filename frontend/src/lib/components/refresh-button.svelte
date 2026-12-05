<script lang="ts">
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Hint from '$lib/components/hint.svelte';
	import { Button } from '$lib/components/ui/button';

	interface Props {
		onclick: () => unknown;
		busy?: boolean;
		label?: string;
		class?: string;
	}

	let { onclick, busy = false, label = 'Refresh', class: className = '' }: Props = $props();

	let running = $state(false);
	let spinning = $derived(busy || running);

	async function run() {
		running = true;
		try {
			await onclick();
		} finally {
			running = false;
		}
	}
</script>

<Hint text={label}>
	{#snippet child(props)}
		<Button
			{...props}
			variant="outline"
			size="icon-sm"
			class={className}
			aria-label={label}
			disabled={spinning}
			onclick={run}
		>
			<RefreshCw class="size-4 {spinning ? 'animate-spin' : ''}" />
		</Button>
	{/snippet}
</Hint>
