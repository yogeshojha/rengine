<script lang="ts">
	import { untrack } from 'svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import X from '@lucide/svelte/icons/x';
	import Crosshair from '@lucide/svelte/icons/crosshair';
	import Building2 from '@lucide/svelte/icons/building-2';
	import TagIcon from '@lucide/svelte/icons/tag';
	import { Button } from '$lib/components/ui/button';
	import ScopePicker, { type PickerItem } from './scope-picker.svelte';
	import { targetsApi } from '$lib/api/targets';
	import { organizationsApi } from '$lib/api/organizations';
	import { tagsApi } from '$lib/api/tags';
	import { isScoped, type TargetScope } from '$lib/utilities/surface-scope';

	interface Props {
		projectSlug: string;
		summaryOnly?: boolean;
		allLabel?: string;
		confirmSelection?: boolean;
		scope: TargetScope;
		known: { id: string; value: string }[];
		onChange: (scope: TargetScope) => void;
	}

	let {
		projectSlug,
		scope,
		known,
		onChange,
		allLabel,
		summaryOnly = false,
		confirmSelection
	}: Props = $props();

	const SUMMARY_LIMIT = 3;
	const visibleIds = $derived(
		summaryOnly ? scope.targetIds?.slice(0, SUMMARY_LIMIT) : scope.targetIds
	);
	const SEARCH_ROWS = 50;
	const SEARCH_DEBOUNCE_MS = 200;

	const names = new SvelteMap<string, string>();
	let targetItems = $state<PickerItem[]>([]);
	let targetsLoading = $state(false);
	let organizations = $state<PickerItem[]>([]);
	let tags = $state<PickerItem[]>([]);
	const NAME_PAGE_SIZE = 100;
	let seq = 0;
	let timer: ReturnType<typeof setTimeout> | undefined;

	$effect(() => {
		for (const t of known) names.set(t.id, t.value);
	});

	$effect(() => {
		const slug = projectSlug;
		untrack(() => void loadLabels(slug));
	});

	$effect(() => {
		const missing = (visibleIds ?? []).filter((id) => !untrack(() => names.has(id)));
		if (missing.length) untrack(() => void nameTargets(missing, projectSlug));
	});

	async function nameTargets(ids: string[], slug: string) {
		if (!slug) return;
		if (ids.length > 1) {
			const page = await targetsApi
				.list({ project_slug: slug, size: NAME_PAGE_SIZE })
				.catch(() => null);
			for (const t of page?.items ?? []) names.set(t.id, t.target_value);
		}
		for (const id of ids.filter((i) => !names.has(i))) {
			targetsApi
				.get(id)
				.then((t) => names.set(t.id, t.target_value))
				.catch(() => {});
		}
	}

	async function loadLabels(slug: string) {
		if (!slug) return;
		const [orgs, tagRows] = await Promise.all([
			organizationsApi.list({ project_slug: slug }).catch(() => []),
			tagsApi.list({ project_slug: slug }).catch(() => [])
		]);
		organizations = orgs.map((o) => ({ id: o.id, label: o.name }));
		tags = tagRows.map((t) => ({ id: t.id, label: t.name, color: t.color }));
	}

	function searchTargets(q: string) {
		clearTimeout(timer);
		timer = setTimeout(() => void runSearch(q), q ? SEARCH_DEBOUNCE_MS : 0);
	}

	async function runSearch(q: string) {
		if (!projectSlug) return;
		const mySeq = ++seq;
		targetsLoading = true;
		try {
			const page = await targetsApi.list({
				project_slug: projectSlug,
				search: q,
				sort_by: 'name',
				sort_dir: 'asc',
				size: SEARCH_ROWS
			});
			if (mySeq !== seq) return;
			for (const t of page.items) names.set(t.id, t.target_value);
			const selected = (scope.targetIds ?? []).map((id) => ({
				id,
				label: names.get(id) ?? id
			}));
			const rest = page.items
				.filter((t) => q || !scope.targetIds?.includes(t.id))
				.map((t) => ({ id: t.id, label: t.target_value }));
			targetItems = q ? rest : [...selected, ...rest];
		} catch {
			if (mySeq === seq) targetItems = [];
		} finally {
			if (mySeq === seq) targetsLoading = false;
		}
	}

	const labelIn = (items: PickerItem[]) => (id: string) =>
		items.find((i) => i.id === id)?.label ?? '';
	const one = (id?: string) => (id ? [id] : []);

	// A compact trigger can reuse the names already loaded by the pickers.
	export function selectionLabel() {
		if (scope.tagId) return labelIn(tags)(scope.tagId) || 'Tag';
		if (scope.organizationId) return labelIn(organizations)(scope.organizationId) || 'Organization';
		const ids = scope.targetIds ?? [];
		if (ids.length > 1) return `${ids.length} targets`;
		return ids.length ? (names.get(ids[0]) ?? '1 target') : '';
	}
</script>

{#if summaryOnly}
	<div class="scopeSummary row wrap" role="group" aria-label="Applied filters">
		{#each visibleIds ?? [] as id (id)}
			<Button
				size="sm"
				variant="outline"
				aria-label={'Remove target ' + (names.get(id) ?? '')}
				onclick={() =>
					onChange({ ...scope, targetIds: scope.targetIds?.filter((value) => value !== id) })}
				><span class="truncate">{names.get(id) ?? 'Target'}</span><X class="i sm" /></Button
			>
		{/each}
		{#if scope.targetIds && scope.targetIds.length > SUMMARY_LIMIT}<span class="sub"
				>+{scope.targetIds.length - SUMMARY_LIMIT} more</span
			>{/if}
		{#if scope.organizationId}<Button
				size="sm"
				variant="outline"
				aria-label="Remove organization"
				onclick={() => onChange({ ...scope, organizationId: undefined })}
				><span class="truncate"
					>{labelIn(organizations)(scope.organizationId) || 'Organization'}</span
				><X class="i sm" /></Button
			>{/if}
		{#if scope.tagId}<Button
				size="sm"
				variant="outline"
				aria-label="Remove tag"
				onclick={() => onChange({ ...scope, tagId: undefined })}
				><span class="truncate">{labelIn(tags)(scope.tagId) || 'Tag'}</span><X
					class="i sm"
				/></Button
			>{/if}
		<Button size="sm" variant="link" class="link" onclick={() => onChange({})}>Clear all</Button>
	</div>
{:else}
	<div
		data-slot="scope-bar"
		class="flex flex-wrap items-center gap-2"
		role="group"
		aria-label="Scope"
	>
		<ScopePicker
			label={allLabel && !scope.targetIds?.length ? allLabel : 'Target'}
			icon={Crosshair}
			items={targetItems}
			selected={scope.targetIds ?? []}
			labelOf={(id) => names.get(id) ?? '…'}
			multiple
			{confirmSelection}
			loading={targetsLoading}
			placeholder="Search targets"
			onSearch={searchTargets}
			onChange={(ids) => onChange({ ...scope, targetIds: ids.length ? ids : undefined })}
		/>
		{#if organizations.length || scope.organizationId}
			<ScopePicker
				label="Organization"
				icon={Building2}
				items={organizations}
				selected={one(scope.organizationId)}
				labelOf={labelIn(organizations)}
				placeholder="Search organizations"
				onChange={(ids) => onChange({ ...scope, organizationId: ids[0] })}
			/>
		{/if}
		{#if tags.length || scope.tagId}
			<ScopePicker
				label="Tag"
				icon={TagIcon}
				items={tags}
				selected={one(scope.tagId)}
				labelOf={labelIn(tags)}
				placeholder="Search tags"
				onChange={(ids) => onChange({ ...scope, tagId: ids[0] })}
			/>
		{/if}
		{#if isScoped(scope)}
			<Button
				variant="ghost"
				size="sm"
				class="h-8 text-muted-foreground"
				onclick={() => onChange({})}
			>
				Clear all
			</Button>
		{/if}
	</div>
{/if}
