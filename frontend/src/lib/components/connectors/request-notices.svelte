<script lang="ts">
	import ShieldAlertIcon from '@lucide/svelte/icons/shield-alert';
	import { Badge } from '$lib/components/ui/badge';
	import Hint from '$lib/components/hint.svelte';
	import {
		NOTICE_HELP,
		NOTICE_LABELS,
		SENSITIVE_NOTICE,
		noticeBadge
	} from '$lib/config/connectors';

	interface Props {
		notices: string[];
		/** `xs` in a table row, `sm` in the sheet */
		size?: 'xs' | 'sm';
		hints?: boolean;
	}

	let { notices, size = 'xs', hints = true }: Props = $props();

	const shape = $derived(size === 'xs' ? 'h-4 gap-1 px-1.5 text-2xs' : 'font-normal');
</script>

{#each notices as notice (notice)}
	<Hint text={hints ? (NOTICE_HELP[notice] ?? null) : null}>
		{#snippet child(props)}
			<span {...props} class="inline-flex">
				<Badge variant={noticeBadge(notice)} class={shape}>
					{#if notice === SENSITIVE_NOTICE}
						<ShieldAlertIcon class={size === 'xs' ? 'size-2.5' : 'size-3'} />
					{/if}
					{NOTICE_LABELS[notice] ?? notice}
				</Badge>
			</span>
		{/snippet}
	</Hint>
{/each}
