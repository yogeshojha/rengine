<script lang="ts">
	let { message = null }: { message?: string | null } = $props();
</script>

{#if message}
	<span class="text-xs leading-5 wrap-anywhere text-destructive">{message}</span>
{/if}
