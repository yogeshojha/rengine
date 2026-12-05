<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';

	interface Props {
		noun: string;
		nounPlural: string;
		total?: number;
		totalCapped?: boolean;
		maxAssets?: number;
		queryActive?: boolean;
		query?: string;
		busy?: boolean;
		onRescanAll?: () => void | Promise<void>;
		onRescanAllOptions?: () => void;
	}

	let {
		noun,
		nounPlural,
		total = 0,
		totalCapped = false,
		maxAssets = 0,
		queryActive = false,
		query = '',
		busy = false,
		onRescanAll,
		onRescanAllOptions
	}: Props = $props();

	let willRun = $derived(maxAssets > 0 ? Math.min(total, maxAssets) : total);
	let overCap = $derived(maxAssets > 0 && (total > maxAssets || totalCapped));
	let matched = $derived(`${formatCount(total)}${totalCapped ? '+' : ''}`);
	let allLabel = $derived(
		overCap
			? `Rescan first ${formatCount(willRun)} of ${matched}`
			: `Rescan all ${formatCount(willRun)} ${willRun === 1 ? noun : nounPlural}`
	);
	let offerAll = $derived(Boolean(onRescanAll) && queryActive && total > 0 && may(Feature.SCANS));

	let confirming = $state(false);
	let confirmTitle = $derived(
		overCap
			? `Rescan first ${formatCount(willRun)} of ${matched} ${nounPlural}`
			: `Rescan ${formatCount(willRun)} ${willRun === 1 ? noun : nounPlural}`
	);

	async function confirm() {
		await onRescanAll?.();
		confirming = false;
	}
</script>

{#if offerAll}
	<div class="border-b bg-primary/[0.06] text-sm dark:bg-primary/10">
		<div class="flex flex-wrap items-center gap-2 px-4 py-2 text-xs text-muted-foreground">
			<Button
				variant="link"
				size="xs"
				class="h-auto px-0 font-medium text-foreground underline underline-offset-2 hover:text-primary has-[>svg]:px-0"
				onclick={() => (confirming = true)}
				disabled={busy}
			>
				{allLabel} matching
			</Button>
			{#if onRescanAllOptions}
				<Button
					variant="link"
					size="xs"
					class="h-auto px-0 font-normal text-muted-foreground underline underline-offset-2 hover:text-foreground"
					onclick={onRescanAllOptions}
					disabled={busy}
				>
					Options
				</Button>
			{/if}
		</div>
	</div>

	<ConfirmDialog
		bind:open={confirming}
		title={confirmTitle}
		description={query ? `Matching ${query}` : undefined}
		confirmLabel="Rescan"
		loadingLabel="Starting"
		loading={busy}
		onOpenChange={(value) => (confirming = value)}
		onConfirm={confirm}
	/>
{/if}
