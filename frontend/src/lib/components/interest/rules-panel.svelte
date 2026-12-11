<script lang="ts">
	import { formatCount } from '$lib/utilities/numbers';
	import { untrack } from 'svelte';
	import Plus from '@lucide/svelte/icons/plus';
	import Search from '@lucide/svelte/icons/search';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import Bell from '@lucide/svelte/icons/bell';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Eye from '@lucide/svelte/icons/eye';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import { toast } from 'svelte-sonner';
	import * as Card from '$lib/components/ui/card';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { Switch } from '$lib/components/ui/switch';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import EmptyState from '$lib/components/empty-state.svelte';
	import Hint from '$lib/components/hint.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import PanelHead from '$lib/components/panel-head.svelte';
	import GrantedControl from '$lib/components/granted-control.svelte';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { interestApi } from '$lib/api/interest';
	import SelectionDeleteBar from '$lib/components/selection-delete-bar.svelte';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import { SvelteSet } from 'svelte/reactivity';
	import { interestCatalog } from '$lib/stores/interest-catalog.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { kindIcon } from '$lib/config/interest';
	import { RULE_MODE, type InterestRule } from '$lib/types/interest';
	import { parseCsv } from '$lib/utilities/parse';
	import RuleSheet from './rule-sheet.svelte';

	let rules = $state<InterestRule[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let q = $state('');
	let editing = $state<InterestRule | null>(null);
	let creating = $state(false);
	let removing = $state<InterestRule | null>(null);
	let removingName = $state('');
	let deleting = $state(false);

	let projectId = $derived(projectsStore.activeProject?.id ?? '');
	let isAdmin = $derived(auth.user?.is_superuser ?? false);
	const triage = $derived(may(Feature.TRIAGE));
	const fixed = (rule: InterestRule): boolean => !triage || (rule.builtin && !isAdmin);
	let keywordRule = $derived(rules.find((r) => r.mode === RULE_MODE.KEYWORD && r.builtin) ?? null);
	let queryRules = $derived(
		rules
			.filter((r) => r !== keywordRule)
			.filter((r) => {
				const needle = q.trim().toLowerCase();
				if (!needle) return true;
				return (
					r.name.toLowerCase().includes(needle) ||
					r.query.toLowerCase().includes(needle) ||
					r.kind_label.toLowerCase().includes(needle)
				);
			})
	);

	$effect(() => {
		untrack(() => interestCatalog.load());
	});

	$effect(() => {
		const id = projectId;
		if (!id) return;
		picked.clear();
		void load(id);
	});

	async function load(id: string): Promise<void> {
		loading = true;
		try {
			rules = await interestApi.rules(id);
			error = null;
		} catch (e) {
			error = e instanceof Error ? e.message : 'Rules not loaded';
		} finally {
			loading = false;
		}
	}

	async function patch(rule: InterestRule, body: Record<string, unknown>): Promise<void> {
		try {
			const updated = await interestApi.updateRule(projectId, rule.id, body);
			rules = rules.map((r) => (r.id === updated.id ? updated : r));
		} catch {
			toast.error(`${rule.name} not updated`);
		}
	}

	const picked = new SvelteSet<string>();

	function toggleCheck(id: string) {
		if (picked.has(id)) picked.delete(id);
		else picked.add(id);
	}

	function confirmRemove(rule: InterestRule): void {
		removing = rule;
		removingName = rule.name;
	}

	async function remove(): Promise<void> {
		const rule = removing;
		if (!rule || deleting) return;
		deleting = true;
		try {
			await interestApi.deleteRule(projectId, rule.id);
			rules = rules.filter((r) => r.id !== rule.id);
			picked.delete(rule.id);
			removing = null;
			toast.success(`${rule.name} deleted`);
		} catch {
			toast.error('Rule not deleted');
		} finally {
			deleting = false;
		}
	}

	function saved(rule: InterestRule): void {
		const exists = rules.some((r) => r.id === rule.id);
		rules = exists ? rules.map((r) => (r.id === rule.id ? rule : r)) : [...rules, rule];
		editing = null;
		creating = false;
	}
</script>

<div class="flex flex-col gap-6">
	{#if keywordRule}
		{@const kr = keywordRule}
		<Card.Root class="gap-0 overflow-hidden py-0">
			<PanelHead title="Keywords" description="Terms that flag a matching asset">
				{#if kr.matches != null}
					<span class="tabular-nums">{formatCount(kr.matches)} flagged</span>
				{/if}
			</PanelHead>
			<div class="flex flex-col gap-3 px-5 py-4">
				<Input
					value={kr.keywords.join(', ')}
					placeholder="admin, ftp, cpanel, dashboard"
					aria-label="Keywords"
					class="font-mono text-sm"
					disabled={fixed(kr)}
					onchange={(e) => patch(kr, { keywords: parseCsv(e.currentTarget.value) })}
				/>
				<div class="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground">
					{#each Object.entries(interestCatalog.catalog?.keyword_fields ?? {}) as [key, label] (key)}
						<label class="flex items-center gap-2">
							<Switch
								checked={kr.keyword_fields.includes(key)}
								disabled={fixed(kr)}
								onCheckedChange={(v) =>
									patch(kr, {
										keyword_fields: v
											? [...kr.keyword_fields, key]
											: kr.keyword_fields.filter((f) => f !== key)
									})}
							/>
							{label}
						</label>
					{/each}
					<label class="flex items-center gap-2">
						<Switch
							checked={kr.live_only}
							disabled={fixed(kr)}
							onCheckedChange={(v) => patch(kr, { live_only: v })}
						/>
						Only assets that answered
					</label>
					<label class="ml-auto flex items-center gap-2">
						<Switch
							checked={kr.notify}
							disabled={fixed(kr)}
							onCheckedChange={(v) => patch(kr, { notify: v })}
						/>
						Notify
					</label>
				</div>
				<p class="text-xs text-muted-foreground">
					{fixed(kr)
						? 'Default keywords are set by an administrator.'
						: 'An edit re-labels every past scan.'}
				</p>
			</div>
		</Card.Root>
	{/if}

	<Card.Root class="gap-0 overflow-hidden py-0">
		<PanelHead title="Rules" description="Saved queries that flag a matching asset">
			<span class="tabular-nums">{queryRules.length} of {rules.length - (keywordRule ? 1 : 0)}</span
			>
		</PanelHead>

		<div class="flex flex-wrap items-center gap-2 border-b px-5 py-2.5">
			<div class="relative min-w-56 flex-1">
				<Search
					class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
				/>
				<Input
					bind:value={q}
					placeholder="Filter rules"
					aria-label="Filter rules"
					class="h-8 pl-8 text-sm"
				/>
			</div>
			<GrantedControl feature={Feature.TRIAGE}>
				{#snippet children({ denied, props })}
					<Button
						{...props}
						size="sm"
						class="h-8"
						disabled={denied}
						onclick={() => (creating = true)}
					>
						<Plus class="size-3.5" />
						New rule
					</Button>
				{/snippet}
			</GrantedControl>
		</div>

		{#if loading}
			<div class="flex flex-col gap-2 p-5">
				{#each Array(5) as _, i (i)}
					<Skeleton class="h-10 w-full" />
				{/each}
			</div>
		{:else if error}
			<EmptyState icon={TriangleAlert} title="Rules not loaded" description={error} bare>
				<Button variant="outline" size="sm" onclick={() => void load(projectId)}>Retry</Button>
			</EmptyState>
		{:else if !queryRules.length}
			<EmptyState icon={Eye} title={q ? 'No rule matches the filter' : 'No rules'} bare />
		{:else}
			<div class="divide-y">
				{#each queryRules as rule (rule.id)}
					{@const Icon = kindIcon(rule.kind)}
					<div class="group flex items-center gap-3 px-5 py-3 hover:bg-accent/40">
						{#if triage && rule.builtin}
							<span class="w-4 shrink-0"></span>
						{:else if triage}
							<Checkbox
								checked={picked.has(rule.id)}
								onCheckedChange={() => toggleCheck(rule.id)}
								aria-label="Select {rule.name}"
								class="shrink-0"
							/>
						{/if}
						<Icon class="size-4 shrink-0 text-muted-foreground" />
						<div class="flex min-w-0 flex-1 flex-col gap-0.5">
							<span class="flex flex-wrap items-center gap-2 text-xs font-medium">
								{rule.name}
								<Badge variant="secondary" class="h-5 px-1.5 text-2xs font-normal">
									{rule.builtin ? 'Default' : 'Custom'}
								</Badge>
								<span class="text-2xs font-normal text-muted-foreground">{rule.kind_label}</span>
								{#if rule.notify}
									<Hint text="Notifies when this rule flags a new asset">
										{#snippet child(props)}
											<span {...props}><Bell class="size-3 text-primary" /></span>
										{/snippet}
									</Hint>
								{/if}
							</span>
							<span class="font-mono text-2xs wrap-anywhere text-muted-foreground"
								>{rule.query}</span
							>
						</div>
						<span
							class="w-16 shrink-0 text-right text-xs tabular-nums {rule.matches
								? ''
								: 'text-muted-foreground'}">{formatCount(rule.matches ?? 0)}</span
						>
						<span class="flex shrink-0 items-center gap-1">
							{#if triage}
								<Button
									variant="ghost"
									size="icon"
									class="size-7 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100"
									onclick={() => (editing = rule)}
									aria-label="Edit {rule.name}"
								>
									<Pencil class="size-3.5" />
								</Button>
							{/if}
							{#if !rule.builtin && triage}
								<Button
									variant="ghost"
									size="icon"
									class="size-7 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100"
									onclick={() => confirmRemove(rule)}
									aria-label="Delete {rule.name}"
								>
									<Trash2 class="size-3.5" />
								</Button>
							{/if}
							<Switch
								checked={rule.enabled}
								disabled={fixed(rule)}
								onCheckedChange={(v) => patch(rule, { enabled: v })}
								aria-label="Enable {rule.name}"
							/>
						</span>
					</div>
				{/each}
			</div>
		{/if}
	</Card.Root>
</div>

<RuleSheet
	rule={editing}
	open={editing !== null || creating}
	{projectId}
	onOpenChange={(v) => {
		if (!v) {
			editing = null;
			creating = false;
		}
	}}
	onSaved={saved}
/>

<ConfirmDialog
	destructive
	confirmLabel="Delete"
	loadingLabel="Deleting"
	open={removing !== null}
	onOpenChange={(v) => {
		if (!v && !deleting) removing = null;
	}}
	title="Delete rule"
	description="Rule {removingName} and its labels on flagged assets are removed."
	loading={deleting}
	onConfirm={remove}
/>

{#if triage}
	<SelectionDeleteBar
		ids={[...picked]}
		noun="rule"
		removes="labels on flagged assets"
		remove={(id) => interestApi.deleteRule(projectId, id)}
		onDone={async () => {
			picked.clear();
			await load(projectId);
		}}
		onClear={() => picked.clear()}
	/>
{/if}
