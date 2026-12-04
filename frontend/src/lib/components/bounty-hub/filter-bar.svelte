<script lang="ts">
	import { untrack } from 'svelte';
	import SearchIcon from '@lucide/svelte/icons/search';
	import XIcon from '@lucide/svelte/icons/x';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as InputGroup from '$lib/components/ui/input-group';
	import * as Select from '$lib/components/ui/select';
	import { Toggle } from '$lib/components/ui/toggle';
	import FacetedFilter from '$lib/components/scans/results/faceted-filter.svelte';
	import {
		DEFAULT_PROGRAM_SORT,
		PROGRAM_STATE_LABELS,
		SUBMISSION_STATE_LABELS,
		SOURCE_LABELS,
		programSorts
	} from '$lib/config/bounty-programs';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { SELECT_NONE } from '$lib/constants';
	import { SEARCH_DEBOUNCE_MS } from '$lib/utilities/scan-status';
	import {
		ProgramSource,
		ProgramState,
		ScopeFilter,
		SubmissionState,
		type BountyProgramFilters,
		type PlatformCount
	} from '$lib/types/bounty-program';

	interface Props {
		filters: BountyProgramFilters;
		platforms: PlatformCount[];
		sourceCounts?: Record<string, number>;
		onChange: (next: BountyProgramFilters) => void;
	}

	let { filters, platforms, sourceCounts = {}, onChange }: Props = $props();

	let draft = $state('');
	let timer: ReturnType<typeof setTimeout> | undefined;

	$effect(() => {
		const applied = filters.q ?? '';
		if (applied !== untrack(() => draft.trim())) draft = applied;
	});

	function clearAll() {
		draft = '';
		clearTimeout(timer);
		onChange({
			q: '',
			state: null,
			submission: null,
			bounty: null,
			bookmarked: null,
			joined: null,
			scope: null,
			platforms: [],
			sources: [],
			sort: filters.sort
		});
	}

	function onSearch(value: string) {
		draft = value;
		clearTimeout(timer);
		timer = setTimeout(() => patch({ q: value.trim() }), SEARCH_DEBOUNCE_MS);
	}

	const platformFacets = $derived(
		platforms
			.filter((p) => p.programs > 0)
			.map((p) => ({ value: p.platform, label: p.label, count: p.programs }))
	);
	const sourceFacets = $derived(
		Object.values(ProgramSource).map((source) => ({
			value: source as string,
			label: SOURCE_LABELS[source],
			count: sourceCounts[source] ?? 0
		}))
	);

	const REWARD = [
		{ value: SELECT_NONE, label: 'Bounty and VDP' },
		{ value: 'bounty', label: 'Pays a bounty' },
		{ value: 'vdp', label: 'VDP only' }
	];
	const STATE = [
		{ value: SELECT_NONE, label: 'Public and private' },
		{ value: ProgramState.Public, label: PROGRAM_STATE_LABELS[ProgramState.Public] },
		{ value: ProgramState.Private, label: PROGRAM_STATE_LABELS[ProgramState.Private] }
	];
	const SUBMISSION = [
		{ value: SELECT_NONE, label: 'Any state' },
		...[SubmissionState.Open, SubmissionState.Paused, SubmissionState.Closed].map((value) => ({
			value,
			label: SUBMISSION_STATE_LABELS[value]
		}))
	];
	const SCOPE = [
		{ value: SELECT_NONE, label: 'Any scope' },
		{ value: ScopeFilter.Importable, label: 'Has scannable assets' },
		{ value: ScopeFilter.None, label: 'No scope recorded' }
	];

	const ACTIVE = 'border-primary/50 bg-primary/5';
	const sorts = $derived(programSorts(may(Feature.BOUNTY_HUB)));
	const sort = $derived(
		sorts.find((s) => s.value === filters.sort) ??
			sorts.find((s) => s.value === DEFAULT_PROGRAM_SORT)
	);
	const sortLabel = $derived(sort?.label ?? '');

	const rewardValue = $derived(
		filters.bounty === true ? 'bounty' : filters.bounty === false ? 'vdp' : SELECT_NONE
	);

	function patch(next: Partial<BountyProgramFilters>) {
		onChange({ ...filters, ...next });
	}

	function label(options: { value: string; label: string }[], value: string): string {
		return options.find((o) => o.value === value)?.label ?? options[0].label;
	}

	const activeCount = $derived(
		[
			filters.q,
			filters.state,
			filters.submission,
			filters.bounty != null ? 'x' : null,
			filters.bookmarked ? 'x' : null,
			filters.joined ? 'x' : null,
			filters.scope,
			filters.platforms?.length ? 'x' : null,
			filters.sources?.length ? 'x' : null
		].filter(Boolean).length
	);
</script>

<div class="flex flex-wrap items-center gap-2 border-b px-4 py-3">
	<InputGroup.Root class="w-auto min-w-56 flex-1">
		<InputGroup.Addon><SearchIcon /></InputGroup.Addon>
		<InputGroup.Input
			value={draft}
			oninput={(e) => onSearch(e.currentTarget.value)}
			placeholder="Search programs"
			aria-label="Search programs"
		/>
	</InputGroup.Root>

	<FacetedFilter
		title="Platform"
		options={platformFacets}
		selected={filters.platforms ?? []}
		onChange={(next) => patch({ platforms: next })}
	/>

	<FacetedFilter
		title="Source"
		options={sourceFacets}
		selected={filters.sources ?? []}
		onChange={(next) => patch({ sources: next })}
	/>

	<Select.Root
		type="single"
		value={filters.state ?? SELECT_NONE}
		onValueChange={(v) => patch({ state: v === SELECT_NONE ? null : (v as ProgramState) })}
	>
		<Select.Trigger class={filters.state ? ACTIVE : ''} aria-label="Program state"
			>{label(STATE, filters.state ?? SELECT_NONE)}</Select.Trigger
		>
		<Select.Content>
			{#each STATE as option (option.value)}
				<Select.Item value={option.value}>{option.label}</Select.Item>
			{/each}
		</Select.Content>
	</Select.Root>

	<Select.Root
		type="single"
		value={rewardValue}
		onValueChange={(v) => patch({ bounty: v === SELECT_NONE ? null : v === 'bounty' })}
	>
		<Select.Trigger class={filters.bounty != null ? ACTIVE : ''} aria-label="Reward"
			>{label(REWARD, rewardValue)}</Select.Trigger
		>
		<Select.Content>
			{#each REWARD as option (option.value)}
				<Select.Item value={option.value}>{option.label}</Select.Item>
			{/each}
		</Select.Content>
	</Select.Root>

	<Select.Root
		type="single"
		value={filters.submission ?? SELECT_NONE}
		onValueChange={(v) => patch({ submission: v === SELECT_NONE ? null : (v as SubmissionState) })}
	>
		<Select.Trigger class={filters.submission ? ACTIVE : ''} aria-label="Submission">
			{label(SUBMISSION, filters.submission ?? SELECT_NONE)}
		</Select.Trigger>
		<Select.Content>
			{#each SUBMISSION as option (option.value)}
				<Select.Item value={option.value}>{option.label}</Select.Item>
			{/each}
		</Select.Content>
	</Select.Root>

	<Select.Root
		type="single"
		value={filters.scope ?? SELECT_NONE}
		onValueChange={(v) => patch({ scope: v === SELECT_NONE ? null : (v as ScopeFilter) })}
	>
		<Select.Trigger class={filters.scope ? ACTIVE : ''} aria-label="Scope"
			>{label(SCOPE, filters.scope ?? SELECT_NONE)}</Select.Trigger
		>
		<Select.Content>
			{#each SCOPE as option (option.value)}
				<Select.Item value={option.value}>{option.label}</Select.Item>
			{/each}
		</Select.Content>
	</Select.Root>

	<Toggle
		pressed={filters.joined === true}
		onPressedChange={(v) => patch({ joined: v ? true : null })}
		variant="outline"
		size="lg"
		class="font-normal"
	>
		Joined
	</Toggle>

	<Toggle
		pressed={filters.bookmarked === true}
		onPressedChange={(v) => patch({ bookmarked: v ? true : null })}
		variant="outline"
		size="lg"
		class="font-normal"
	>
		Following
	</Toggle>

	{#if activeCount > 0}
		<Button size="sm" variant="ghost" onclick={clearAll}>
			<XIcon class="size-3.5" />
			Clear
			<Badge variant="secondary" class="h-5 px-1.5 text-xs tabular-nums">{activeCount}</Badge>
		</Button>
	{/if}

	<div class="ml-auto">
		<Select.Root
			type="single"
			value={sort?.value ?? DEFAULT_PROGRAM_SORT}
			onValueChange={(v) => patch({ sort: v })}
		>
			<Select.Trigger aria-label="Sort programs by {sortLabel}">
				{sortLabel}
			</Select.Trigger>
			<Select.Content>
				{#each sorts as option (option.value)}
					<Select.Item value={option.value}>{option.label}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
	</div>
</div>
