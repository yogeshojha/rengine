<script lang="ts">
	import X from '@lucide/svelte/icons/x';
	import Check from '@lucide/svelte/icons/check';
	import Plus from '@lucide/svelte/icons/plus';
	import Search from '@lucide/svelte/icons/search';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as Popover from '$lib/components/ui/popover';
	import * as Command from '$lib/components/ui/command';
	import { DEFAULT_TAG_COLOR, TAG_COLORS } from '$lib/config/tags';

	interface TagItem {
		id: string;
		label: string;
		color: string;
	}

	interface Props {
		items: TagItem[];
		selected: TagItem[];
		onSelect: (item: TagItem) => void;
		onRemove: (item: TagItem) => void;
		onCreate?: (label: string, color: string) => void;
		placeholder?: string;
	}

	let {
		items,
		selected,
		onSelect,
		onRemove,
		onCreate,
		placeholder = 'Search tags'
	}: Props = $props();

	let open = $state(false);
	let searchValue = $state('');
	let showColorPicker = $state(false);
	let selectedColor = $state(DEFAULT_TAG_COLOR);
	let colorPickerEl = $state<HTMLDivElement | null>(null);

	$effect(() => {
		if (showColorPicker) colorPickerEl?.focus();
	});

	let filteredItems = $derived(
		items.filter(
			(item) =>
				item.label.toLowerCase().includes(searchValue.toLowerCase()) &&
				!selected.some((s) => s.id === item.id)
		)
	);

	let showCreateOption = $derived(
		searchValue.trim() !== '' &&
			!items.some((item) => item.label.toLowerCase() === searchValue.toLowerCase())
	);

	function handleSelect(item: TagItem) {
		onSelect(item);
		searchValue = '';
	}

	function handleStartCreate() {
		showColorPicker = true;
	}

	function handleConfirmCreate() {
		if (onCreate && searchValue.trim()) {
			onCreate(searchValue.trim(), selectedColor);
			searchValue = '';
			showColorPicker = false;
			selectedColor = DEFAULT_TAG_COLOR;
		}
	}

	function handleCancelCreate() {
		showColorPicker = false;
	}

	function handleSearchKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter' && showCreateOption) {
			e.preventDefault();
			handleStartCreate();
		}
	}

	function handleColorKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter') {
			e.preventDefault();
			handleConfirmCreate();
		}
	}
</script>

<div class="space-y-2">
	{#if selected.length > 0}
		<div class="flex flex-wrap gap-1.5">
			{#each selected as item (item.id)}
				<Badge
					variant="secondary"
					class="max-w-full min-w-0 gap-1.5 overflow-visible border pr-0.5 font-normal"
					style="background-color: {item.color}15; color: color-mix(in oklch, {item.color} 55%, var(--foreground)); border-color: {item.color}30;"
				>
					<span class="h-2 w-2 rounded-full shrink-0" style="background-color: {item.color}"></span>
					<span class="min-w-0 wrap-anywhere">{item.label}</span>
					<Button
						variant="ghost"
						size="icon-xs"
						class="hit-24 size-4 shrink-0 rounded-full text-current hover:bg-foreground/10 hover:text-current"
						aria-label="Remove {item.label}"
						onclick={() => onRemove(item)}
					>
						<X class="size-3" />
					</Button>
				</Badge>
			{/each}
		</div>
	{/if}

	<Popover.Root bind:open>
		<Popover.Trigger class="w-full">
			{#snippet child({ props })}
				<Button
					{...props}
					variant="outline"
					role="combobox"
					aria-label={placeholder}
					class="w-full justify-start text-muted-foreground font-normal h-9"
				>
					<Search class="h-4 w-4 shrink-0" />
					{placeholder}
				</Button>
			{/snippet}
		</Popover.Trigger>
		<Popover.Content class="w-(--bits-popover-anchor-width) p-0" align="start">
			{#if showColorPicker}
				<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
				<div
					bind:this={colorPickerEl}
					class="p-3 space-y-3"
					role="group"
					aria-label="Color for {searchValue}"
					tabindex="-1"
					onkeydown={handleColorKeydown}
				>
					<div class="flex items-center justify-between">
						<span class="text-sm font-medium">Color for "{searchValue}"</span>
					</div>
					<div class="flex flex-wrap gap-2">
						{#each TAG_COLORS as color (color)}
							<button
								type="button"
								class="h-6 w-6 rounded-full border-2 outline-none focus-visible:ring-[3px] focus-visible:ring-ring/70 {selectedColor ===
								color
									? 'border-foreground'
									: 'border-transparent'}"
								style="background-color: {color}"
								aria-label="Color {color}"
								aria-pressed={selectedColor === color}
								onclick={() => (selectedColor = color)}
							>
								{#if selectedColor === color}
									<Check class="h-3 w-3 text-white mx-auto" />
								{/if}
							</button>
						{/each}
					</div>
					<div class="flex items-center gap-2 pt-1">
						<Button variant="ghost" size="sm" onclick={handleCancelCreate}>Cancel</Button>
						<Button size="sm" onclick={handleConfirmCreate}>
							<span class="h-2.5 w-2.5 rounded-full" style="background-color: {selectedColor}"
							></span>
							Create tag
						</Button>
					</div>
				</div>
			{:else}
				<Command.Root shouldFilter={false}>
					<Command.Input {placeholder} bind:value={searchValue} onkeydown={handleSearchKeydown} />
					<Command.List class="max-h-72">
						<Command.Empty>
							{#if !showCreateOption}
								No tags
							{/if}
						</Command.Empty>
						<Command.Group>
							{#each filteredItems as item (item.id)}
								<Command.Item
									value={item.id}
									onSelect={() => handleSelect(item)}
									class="flex items-center gap-2"
								>
									<span
										class="h-2.5 w-2.5 rounded-full shrink-0"
										style="background-color: {item.color}"
									></span>
									<span class="flex-1 truncate">{item.label}</span>
								</Command.Item>
							{/each}
						</Command.Group>

						{#if showCreateOption}
							<Command.Group>
								<Command.Item
									value="__create__"
									onSelect={handleStartCreate}
									class="flex items-center gap-2 text-primary"
								>
									<Plus class="h-4 w-4" />
									<span>Create "{searchValue}"</span>
								</Command.Item>
							</Command.Group>
						{/if}
					</Command.List>
				</Command.Root>
			{/if}
		</Popover.Content>
	</Popover.Root>
</div>
