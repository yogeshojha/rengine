<script lang="ts">
	import { Skeleton } from '$lib/components/ui/skeleton';
	import Plus from '@lucide/svelte/icons/plus';
	import Search from '@lucide/svelte/icons/search';
	import X from '@lucide/svelte/icons/x';
	import * as Popover from '$lib/components/ui/popover';
	import { Spinner } from '$lib/components/ui/spinner';
	import { targetsApi } from '$lib/api/targets';
	import type { Target } from '$lib/types/target';
	import { targetTypeLabel } from '$lib/types/scan-engine';
	import { chipFor, invalidTargetMessage, resolveTargetValue, splitTargetInput } from './targets';
	import type { TargetChip } from './launch-state.svelte';

	interface Props {
		chips: TargetChip[];
		projectSlug: string;
		disabled?: boolean;
		loading?: boolean;
		onAdd: (chip: TargetChip) => void;
		onRemove: (key: string) => void;
	}

	let { chips, projectSlug, disabled = false, loading = false, onAdd, onRemove }: Props = $props();

	const SEARCH_DEBOUNCE_MS = 200;
	const MIN_QUERY = 2;

	let query = $state('');
	let inputEl = $state<HTMLInputElement | null>(null);
	let boxEl = $state<HTMLDivElement | null>(null);
	let suggestions = $state<Target[]>([]);
	let searching = $state(false);
	let adding = $state(false);
	let highlight = $state(-1);
	let error = $state<string | null>(null);
	let dismissed = $state(false);

	let trimmed = $derived(query.trim());
	let visible = $derived(suggestions.filter((t) => !chips.some((c) => c.id === t.id)));
	let open = $derived(
		!dismissed && trimmed.length >= MIN_QUERY && (visible.length > 0 || searching)
	);

	$effect(() => {
		const q = trimmed;
		highlight = -1;
		if (q.length < MIN_QUERY) {
			suggestions = [];
			searching = false;
			return;
		}
		searching = true;
		let live = true;
		const timer = setTimeout(async () => {
			const found = await targetsApi.searchByValue(q, projectSlug).catch(() => []);
			if (!live) return;
			suggestions = found;
			searching = false;
		}, SEARCH_DEBOUNCE_MS);
		return () => {
			live = false;
			clearTimeout(timer);
		};
	});

	$effect(() => {
		if (!open) return;
		const close = (e: Event) => {
			const node = e.target instanceof Element ? e.target : null;
			if (node && (boxEl?.contains(node) || node.closest('[data-slot=popover-content]'))) return;
			dismissed = true;
		};
		window.addEventListener('scroll', close, true);
		return () => window.removeEventListener('scroll', close, true);
	});

	function pick(target: Target) {
		onAdd(chipFor(target));
		query = '';
		error = null;
	}

	async function commitTyped() {
		const values = splitTargetInput(query);
		if (values.length === 0) return;
		adding = true;
		error = null;
		const rejected: string[] = [];
		try {
			for (const value of values) {
				const exact = visible.find((t) => t.target_value.toLowerCase() === value.toLowerCase());
				if (exact) {
					onAdd(chipFor(exact));
					continue;
				}
				const chip = await resolveTargetValue(value, projectSlug);
				if (chip) onAdd(chip);
				else rejected.push(value);
			}
		} catch (e) {
			error = e instanceof Error ? e.message : 'Target not checked';
			return;
		} finally {
			adding = false;
		}
		query = rejected.join(' ');
		dismissed = true;
		error = rejected.length ? invalidTargetMessage(rejected) : null;
	}

	function onKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter') {
			if (highlight >= 0 && visible[highlight]) {
				e.preventDefault();
				e.stopPropagation();
				pick(visible[highlight]);
				return;
			}
			if (trimmed) {
				e.preventDefault();
				e.stopPropagation();
				commitTyped();
			}
			return;
		}
		if (e.key === ',' || e.key === ' ') {
			if (trimmed) {
				e.preventDefault();
				commitTyped();
			}
			return;
		}
		if (e.key === 'ArrowDown' && visible.length) {
			e.preventDefault();
			dismissed = false;
			highlight = (highlight + 1) % visible.length;
		} else if (e.key === 'ArrowUp' && visible.length) {
			e.preventDefault();
			dismissed = false;
			highlight = highlight <= 0 ? visible.length - 1 : highlight - 1;
		} else if (e.key === 'Backspace' && !query && chips.length) {
			onRemove(chips[chips.length - 1].key);
		} else if (e.key === 'Escape' && query) {
			e.stopPropagation();
			query = '';
		}
	}

	function onPaste(e: ClipboardEvent) {
		const text = e.clipboardData?.getData('text') ?? '';
		if (!/[\s,;]/.test(text.trim())) return;
		e.preventDefault();
		query = `${query} ${text}`.trim();
		commitTyped();
	}
</script>

<div class="flex flex-col gap-1.5">
	<Popover.Root {open}>
		<Popover.Trigger>
			{#snippet child({ props })}
				<!-- svelte-ignore a11y_no_static_element_interactions -->
				<div
					{...props}
					bind:this={boxEl}
					class="flex min-h-9 w-full flex-wrap items-center gap-1.5 rounded-md border border-input bg-background px-2 py-1 text-sm shadow-xs transition-[color,box-shadow] focus-within:border-ring focus-within:ring-[3px] focus-within:ring-ring/70 {error
						? 'border-destructive'
						: ''}"
					onclick={() => inputEl?.focus()}
					onkeydown={(e) => e.key === 'Enter' && e.stopPropagation()}
				>
					{#if chips.length === 0}
						<Search class="ml-1 size-4 shrink-0 text-muted-foreground" />
					{/if}
					{#each chips as chip (chip.key)}
						<span
							class="inline-flex h-6 max-w-full min-w-0 items-center gap-1 rounded-sm bg-muted pr-0.5 pl-2 text-secondary-foreground"
						>
							<span class="min-w-0 truncate font-mono text-xs">{chip.value}</span>
							{#if !chip.id}
								<span
									class="rounded-full border border-border bg-background px-1.5 text-2xs leading-4 text-muted-foreground"
								>
									New
								</span>
							{/if}
							<button
								type="button"
								class="hit-24 rounded-sm p-0.5 text-muted-foreground hover:bg-foreground/10 hover:text-foreground"
								aria-label="Remove {chip.value}"
								{disabled}
								onclick={(e) => {
									e.stopPropagation();
									onRemove(chip.key);
								}}
							>
								<X class="size-3" />
							</button>
						</span>
					{/each}
					<input
						bind:this={inputEl}
						bind:value={query}
						class="h-6 min-w-40 flex-1 bg-transparent outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
						aria-label={chips.length ? 'Add another target' : 'Targets'}
						placeholder={chips.length
							? 'Add another target'
							: 'Domain, IP address, CIDR range, URL or ASN'}
						autocomplete="off"
						spellcheck="false"
						disabled={disabled || loading}
						onkeydown={onKeydown}
						oninput={() => (dismissed = false)}
						onpaste={onPaste}
					/>
					{#if adding || loading}
						<Spinner class="size-3.5 text-muted-foreground" />
					{/if}
				</div>
			{/snippet}
		</Popover.Trigger>
		<Popover.Content
			class="w-(--bits-popover-anchor-width) p-1"
			align="start"
			sideOffset={4}
			trapFocus={false}
			onOpenAutoFocus={(e) => e.preventDefault()}
			onCloseAutoFocus={(e) => e.preventDefault()}
			interactOutsideBehavior="ignore"
		>
			{#if visible.length === 0}
				<div class="flex flex-col gap-1" aria-busy="true">
					{#each Array(4) as _, i (i)}
						<div class="flex h-8 items-center gap-2 px-2">
							<Skeleton class="size-3.5 shrink-0 rounded" />
							<Skeleton class="h-3.5 {i % 2 ? 'w-32' : 'w-44'} max-w-full" />
						</div>
					{/each}
				</div>
			{:else}
				<ul role="listbox" aria-label="Matching targets">
					{#each visible as target, i (target.id)}
						<li>
							<button
								type="button"
								role="option"
								aria-selected={i === highlight}
								class="flex h-8 w-full items-center gap-2 rounded-sm px-2 text-left text-sm hover:bg-accent {i ===
								highlight
									? 'bg-accent'
									: ''}"
								onmousedown={(e) => e.preventDefault()}
								onclick={() => pick(target)}
							>
								<span class="min-w-0 flex-1 truncate font-mono text-xs">{target.target_value}</span>
								<span class="text-2xs text-muted-foreground">
									{targetTypeLabel(target.target_type)}
								</span>
							</button>
						</li>
					{/each}
					{#if trimmed && !visible.some((t) => t.target_value.toLowerCase() === trimmed.toLowerCase())}
						<li>
							<button
								type="button"
								class="flex h-8 w-full items-center gap-2 rounded-sm px-2 text-left text-sm text-muted-foreground hover:bg-accent hover:text-foreground"
								onmousedown={(e) => e.preventDefault()}
								onclick={commitTyped}
							>
								<Plus class="size-3.5" />
								<span class="truncate">Add <span class="font-mono text-xs">{trimmed}</span></span>
							</button>
						</li>
					{/if}
				</ul>
			{/if}
		</Popover.Content>
	</Popover.Root>
	{#if error}
		<p role="alert" class="text-2xs text-destructive">{error}</p>
	{:else if chips.length > 1}
		<p class="text-2xs text-muted-foreground">Each target runs as its own scan.</p>
	{/if}
</div>
