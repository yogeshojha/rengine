<script lang="ts">
	import { untrack } from 'svelte';
	import ArrowUpDown from '@lucide/svelte/icons/arrow-up-down';
	import SearchIcon from '@lucide/svelte/icons/search';
	import * as InputGroup from '$lib/components/ui/input-group';
	import * as Select from '$lib/components/ui/select';
	import FilterToolbar from '$lib/components/scans/results/table/filter-toolbar.svelte';
	import type { FacetSpec, SignalSpec } from '$lib/components/scans/results/table/filter-toolbar';
	import {
		DEFAULT_PROGRAM_SORT,
		PROGRAM_STATE_LABELS,
		REWARD_LABELS,
		SCOPE_FILTER_LABELS,
		SUBMISSION_STATE_LABELS,
		SOURCE_LABELS,
		RewardFilter,
		programSorts
	} from '$lib/config/bounty-programs';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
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

	function patch(next: Partial<BountyProgramFilters>) {
		onChange({ ...filters, ...next });
	}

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

	const options = <T extends string>(labels: Record<T, string>, values: T[]) =>
		values.map((value) => ({ value: value as string, label: labels[value] }));

	const VISIBILITY = options(PROGRAM_STATE_LABELS, [ProgramState.Public, ProgramState.Private]);
	const REWARD = options(REWARD_LABELS, [RewardFilter.Bounty, RewardFilter.Vdp]);
	const SUBMISSION = options(SUBMISSION_STATE_LABELS, [
		SubmissionState.Open,
		SubmissionState.Paused,
		SubmissionState.Closed
	]);
	const SCOPE = options(SCOPE_FILTER_LABELS, [ScopeFilter.Importable, ScopeFilter.None]);

	const one = (value: string | null | undefined) => (value ? [value] : []);

	let reward = $derived(
		filters.bounty == null ? null : filters.bounty ? RewardFilter.Bounty : RewardFilter.Vdp
	);

	let facets = $derived<FacetSpec[]>([
		{
			key: 'platform',
			label: 'Platform',
			options: platforms
				.filter((p) => p.programs > 0)
				.map((p) => ({ value: p.platform, label: p.label, count: p.programs })),
			selected: filters.platforms ?? [],
			onChange: (next) => patch({ platforms: next })
		},
		{
			key: 'source',
			label: 'Source',
			options: Object.values(ProgramSource).map((source) => ({
				value: source as string,
				label: SOURCE_LABELS[source],
				count: sourceCounts[source] ?? 0
			})),
			selected: filters.sources ?? [],
			onChange: (next) => patch({ sources: next })
		},
		{
			key: 'visibility',
			label: 'Visibility',
			options: VISIBILITY,
			selected: one(filters.state),
			single: true,
			onChange: (next) => patch({ state: (next[0] as ProgramState) ?? null })
		},
		{
			key: 'type',
			label: 'Type',
			options: REWARD,
			selected: one(reward),
			single: true,
			onChange: (next) => patch({ bounty: next.length ? next[0] === RewardFilter.Bounty : null })
		},
		{
			key: 'state',
			label: 'State',
			options: SUBMISSION,
			selected: one(filters.submission),
			single: true,
			onChange: (next) => patch({ submission: (next[0] as SubmissionState) ?? null })
		},
		{
			key: 'scope',
			label: 'Scope',
			options: SCOPE,
			selected: one(filters.scope),
			single: true,
			onChange: (next) => patch({ scope: (next[0] as ScopeFilter) ?? null })
		}
	]);

	let signals = $derived<SignalSpec[]>([
		{
			key: 'joined',
			label: 'Joined',
			on: filters.joined === true,
			onToggle: () => patch({ joined: filters.joined ? null : true })
		},
		{
			key: 'following',
			label: 'Following',
			on: filters.bookmarked === true,
			onToggle: () => patch({ bookmarked: filters.bookmarked ? null : true })
		}
	]);

	const sorts = $derived(programSorts(may(Feature.BOUNTY_HUB)));
	const sort = $derived(
		sorts.find((s) => s.value === filters.sort) ??
			sorts.find((s) => s.value === DEFAULT_PROGRAM_SORT)
	);
	const sortLabel = $derived(sort?.label ?? '');
</script>

<div class="border-b px-3 py-2">
	<InputGroup.Root class="h-8">
		<InputGroup.Addon><SearchIcon /></InputGroup.Addon>
		<InputGroup.Input
			value={draft}
			oninput={(e) => onSearch(e.currentTarget.value)}
			placeholder="Search programs"
			aria-label="Search programs"
		/>
	</InputGroup.Root>
</div>

<FilterToolbar {facets} {signals} onClear={clearAll}>
	{#snippet tools()}
		<Select.Root
			type="single"
			value={sort?.value ?? DEFAULT_PROGRAM_SORT}
			onValueChange={(v) => patch({ sort: v })}
		>
			<Select.Trigger size="sm" class="gap-2" aria-label="Sort programs by {sortLabel}">
				<ArrowUpDown class="size-3.5 text-muted-foreground" />
				<span class="hidden sm:inline">{sortLabel}</span>
			</Select.Trigger>
			<Select.Content align="end">
				{#each sorts as option (option.value)}
					<Select.Item value={option.value}>{option.label}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
	{/snippet}
</FilterToolbar>
