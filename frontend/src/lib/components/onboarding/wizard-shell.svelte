<script lang="ts">
	import type { Snippet } from 'svelte';
	import BrandMark from '$lib/components/icons/brand-mark.svelte';
	import { Progress } from '$lib/components/ui/progress/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { PRODUCT_NAME } from '$lib/constants';
	import type { IconComponent } from '$lib/config/icons';
	import WizardFooter from './wizard-footer.svelte';
	import type { StepFooter } from '$lib/types/onboarding';

	interface StepMeta {
		title: string;
		description?: string;
		icon: IconComponent;
	}

	interface Props {
		steps: StepMeta[];
		currentIndex: number;
		footer: StepFooter;
		onBack: () => void;
		onSkip: () => void;
		isFirst: boolean;
		isLast: boolean;
		children: Snippet;
	}

	let { steps, currentIndex, footer, onBack, onSkip, isFirst, isLast, children }: Props = $props();

	let total = $derived(steps.length);
	let current = $derived(steps[currentIndex]);
	let pct = $derived(total > 0 ? Math.round(((currentIndex + 1) / total) * 100) : 0);

	let bodyEl = $state<HTMLElement | null>(null);
	$effect(() => {
		const _step = currentIndex;
		bodyEl?.focus({ preventScroll: true });
	});
</script>

{#snippet brand()}
	<div class="flex items-center gap-2">
		<BrandMark />
		<span class="text-sm font-semibold tracking-tight">{PRODUCT_NAME} setup</span>
	</div>
{/snippet}

<div class="sr-only" role="status" aria-live="polite">
	Step {currentIndex + 1} of {total}, {current?.title}
</div>

{#if current}
	{@const Icon = current.icon}
	<div class="flex h-dvh bg-background">
		<aside
			class="hidden w-[38%] max-w-lg shrink-0 flex-col justify-between border-r bg-muted/30 p-10 lg:flex xl:p-14"
		>
			{@render brand()}

			<div class="flex flex-col gap-5 py-10">
				<div
					class="flex size-12 items-center justify-center rounded-xl border bg-background text-foreground"
				>
					<Icon class="size-6" />
				</div>
				<div class="space-y-3">
					<h1 class="text-3xl font-semibold leading-tight tracking-tight text-foreground">
						{current.title}
					</h1>
					{#if current.description}
						<p class="text-base leading-relaxed text-muted-foreground">{current.description}</p>
					{/if}
				</div>
			</div>

			<div class="space-y-2.5">
				<div class="flex items-center justify-between text-xs font-medium text-muted-foreground">
					<span>Step {currentIndex + 1} of {total}</span>
					<span class="tabular-nums">{pct}%</span>
				</div>
				<Progress value={pct} class="h-1" />
			</div>
		</aside>

		<div class="flex min-w-0 flex-1 flex-col">
			<header class="shrink-0 border-b lg:hidden">
				<div class="flex items-center justify-between px-6 py-3">
					{@render brand()}
					<span class="text-xs font-medium tabular-nums text-muted-foreground">
						{currentIndex + 1} / {total}
					</span>
				</div>
				<Progress value={pct} class="h-0.5 w-full rounded-none" />
				<div class="space-y-1 px-6 pb-4 pt-3">
					<h1 class="text-lg font-semibold tracking-tight">{current.title}</h1>
					{#if current.description}
						<p class="text-sm text-muted-foreground">{current.description}</p>
					{/if}
				</div>
			</header>

			<main class="min-h-0 flex-1" aria-label="Setup">
				<ScrollArea class="h-full">
					<div
						bind:this={bodyEl}
						tabindex="-1"
						class="mx-auto flex w-full max-w-2xl flex-col gap-4 px-6 py-8 outline-none sm:px-10 lg:py-14"
					>
						{@render children()}
					</div>
				</ScrollArea>
			</main>

			<footer class="shrink-0 border-t">
				<div class="mx-auto w-full max-w-2xl px-6 py-4 sm:px-10">
					<WizardFooter
						{onBack}
						{onSkip}
						isFirst={isFirst || isLast}
						onNext={footer.onNext}
						nextLabel={footer.nextLabel}
						nextLoading={footer.nextLoading}
						nextLoadingLabel={footer.nextLoadingLabel}
						nextDisabled={footer.nextDisabled}
						canSkip={footer.canSkip}
					/>
				</div>
			</footer>
		</div>
	</div>
{/if}
