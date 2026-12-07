<script lang="ts">
	import { Feature } from '$lib/config/features';
	import { may, refusal } from '$lib/utilities/features';
	import { pageTitle } from '$lib/utilities/page-title';
	import { onMount, tick, untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { page } from '$app/state';
	import { goto, beforeNavigate } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import AlertTriangle from '@lucide/svelte/icons/alert-triangle';
	import SearchX from '@lucide/svelte/icons/search-x';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import BackLink from '$lib/components/back-link.svelte';
	import Copy from '@lucide/svelte/icons/copy';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import Save from '@lucide/svelte/icons/save';
	import Check from '@lucide/svelte/icons/check';
	import Play from '@lucide/svelte/icons/play';
	import MoreHorizontal from '@lucide/svelte/icons/more-horizontal';
	import Settings from '@lucide/svelte/icons/settings';
	import GitCompare from '@lucide/svelte/icons/git-compare';

	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { Separator } from '$lib/components/ui/separator';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import * as ButtonGroup from '$lib/components/ui/button-group';
	import * as Kbd from '$lib/components/ui/kbd';
	import * as Resizable from '$lib/components/ui/resizable';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import Hint from '$lib/components/hint.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { ApiError } from '$lib/api/client';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';

	import { scanContextsStore } from '$lib/stores/scan-contexts.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { proxiesStore } from '$lib/stores/proxies.svelte';
	import { breadcrumbStore } from '$lib/stores/breadcrumbs.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { scanContextsApi } from '$lib/api/scan-contexts';
	import { ROUTES, routeLabels } from '$lib/config/routes';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import { IsMobile } from '$lib/hooks/is-mobile.svelte';
	import { MOD_KEY } from '$lib/utils';

	import ContextSections from '$lib/components/contexts/context-sections.svelte';
	import ContextEffect from '$lib/components/contexts/context-effect.svelte';
	import ContextFacets from '$lib/components/contexts/context-facets.svelte';
	import {
		validateDraft,
		buildContextPayload,
		draftIssues
	} from '$lib/components/contexts/context-form';
	import { contextFacets } from '$lib/components/contexts/context-summary';
	import type { ContextFormSection } from '$lib/components/contexts/context-form';
	import { contextTemplate, templateDraft } from '$lib/components/contexts/context-templates';

	import type {
		ScanContextRead,
		ScanContextCreate,
		ScanContextUpdate
	} from '$lib/types/scan-context';

	type Draft = ScanContextCreate;

	const PAGE_SECTIONS: ContextFormSection[] = [
		'auth',
		'rate',
		'scope',
		'runtime',
		'proxy',
		'identity'
	];

	let contextId = $derived(page.params.id);
	let isNew = $derived(contextId === 'new');
	const isNarrow = new IsMobile(1100);

	let loaded = $state<ScanContextRead | null>(null);
	let draft = $state<Draft | null>(null);
	let isLoading = $state(false);
	let loadError = $state<string | null>(null);
	let missing = $state(false);
	let isSaving = $state(false);
	let isDuplicating = $state(false);
	let showDeleteDialog = $state(false);
	let isDeleting = $state(false);
	let showLaunch = $state(false);
	let mobileView = $state<'form' | 'effect'>('form');

	let nameInputEl = $state<HTMLInputElement | null>(null);

	let showLeaveDialog = $state(false);
	let pendingNav: (() => void) | null = $state(null);
	let bypassGuard = false;

	let touchedSecrets = new SvelteSet<string>();
	let seedKey = $state(0);

	let baseline = $state<string>('');
	let hasUnsavedChanges = $derived.by(() => {
		if (!draft) return false;
		return JSON.stringify(draft) !== baseline;
	});

	let validationIssue = $derived(draft ? validateDraft(draft) : null);
	let isValid = $derived(validationIssue === null);
	let hasName = $derived(Boolean(draft?.name.trim()));
	let attemptedSave = $state(false);
	const setupRefused = $derived(refusal(Feature.SCAN_SETUP));
	const saveDisabled = $derived(
		!!setupRefused || (!isNew && !hasUnsavedChanges) || !hasName || (!isValid && attemptedSave)
	);
	const showIssue = $derived(Boolean(validationIssue) && (attemptedSave || !isNew));
	const nameHint = $derived(isNew && !attemptedSave && !hasName);

	let open = $state<Record<ContextFormSection, boolean>>({
		identity: false,
		auth: true,
		rate: false,
		scope: false,
		runtime: false,
		proxy: false
	});

	const proxyName = $derived(
		draft?.proxy_id
			? (proxiesStore.proxies.find((p) => p.id === draft?.proxy_id)?.name ?? null)
			: null
	);

	const isAdmin = $derived(Boolean(auth.user?.is_superuser));

	$effect(() => {
		if (isAdmin && !proxiesStore.hasFetched) untrack(() => proxiesStore.fetch());
	});

	let proxyPreset = false;
	$effect(() => {
		const fallback = proxiesStore.defaultId;
		if (!isAdmin || !isNew || !draft || proxyPreset || !proxiesStore.hasFetched) return;
		proxyPreset = true;
		if (fallback && !draft.proxy_id) {
			untrack(() => {
				if (!draft) return;
				draft.proxy_id = fallback;
				baseline = JSON.stringify({ ...JSON.parse(baseline), proxy_id: fallback });
			});
		}
	});

	$effect(() => {
		const project = projectsStore.activeProject;
		const id = contextId;
		if (!project) return;
		untrack(() => {
			if (id === 'new') initNew();
			else if (id) loadContext(id, project.id);
		});
	});

	$effect(() => {
		if (isNew && nameInputEl) nameInputEl.focus();
	});

	$effect(() => {
		const current = loaded;
		if (!current) return;
		breadcrumbStore.set(current.id, current.name);
		return () => breadcrumbStore.remove(current.id);
	});

	beforeNavigate((nav) => {
		if (bypassGuard) {
			bypassGuard = false;
			return;
		}
		if (!hasUnsavedChanges || showLeaveDialog) return;
		if (nav.willUnload) return;
		nav.cancel();
		pendingNav = () => {
			bypassGuard = true;
			if (nav.to) goto(nav.to.url);
		};
		showLeaveDialog = true;
	});

	onMount(() => {
		const onKey = (e: KeyboardEvent) => {
			if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
				e.preventDefault();
				if (draft && !isSaving) handleSave();
			}
		};
		const onBeforeUnload = (e: BeforeUnloadEvent) => {
			if (!hasUnsavedChanges) return;
			e.preventDefault();
			e.returnValue = '';
		};
		window.addEventListener('keydown', onKey);
		window.addEventListener('beforeunload', onBeforeUnload);
		return () => {
			window.removeEventListener('keydown', onKey);
			window.removeEventListener('beforeunload', onBeforeUnload);
		};
	});

	function confirmLeave() {
		showLeaveDialog = false;
		const go = pendingNav;
		pendingNav = null;
		go?.();
	}

	function cancelLeave() {
		showLeaveDialog = false;
		pendingNav = null;
	}

	function initNew() {
		const templateKey = page.url.searchParams.get('template');
		const template = contextTemplate(templateKey);
		draft = templateDraft(templateKey);
		proxyPreset = false;
		loaded = null;
		baseline = JSON.stringify(draft);
		touchedSecrets.clear();
		seedKey++;
		if (template) open = { ...open, auth: template.focus === 'auth', [template.focus]: true };
	}

	/** Open the sections that hold a value, else Authentication. */
	function sectionsFor(d: Draft): Record<ContextFormSection, boolean> {
		// eslint-disable-next-line svelte/prefer-svelte-reactivity
		const set = new Set<string>(
			contextFacets(d)
				.filter((f) => f.set)
				.map((f) => (f.key === 'headers' ? 'auth' : f.key))
		);
		for (const issue of draftIssues(d)) if (issue.section !== 'identity') set.add(issue.section);
		if (set.size === 0) set.add('auth');
		if (d.description?.trim()) set.add('identity');
		return {
			identity: set.has('identity'),
			auth: set.has('auth'),
			rate: set.has('rate'),
			scope: set.has('scope'),
			runtime: set.has('runtime'),
			proxy: set.has('proxy')
		};
	}

	let openedFor = '';
	function openSectionsOnce(id: string, d: Draft) {
		if (openedFor === id) return;
		openedFor = id;
		open = sectionsFor(d);
	}

	function readToDraft(ctx: ScanContextRead): Draft {
		return {
			name: ctx.name,
			description: ctx.description,
			auth_type: ctx.auth_type,
			auth: { ...ctx.auth },
			extra_headers: ctx.extra_headers.map((h) => ({ ...h })),
			global_rate_limit_override: ctx.global_rate_limit_override,
			per_tool_rate_overrides: { ...ctx.per_tool_rate_overrides },
			thread_multiplier: ctx.thread_multiplier,
			timeout_multiplier: ctx.timeout_multiplier,
			excluded_subdomains: [...ctx.excluded_subdomains],
			excluded_paths: [...ctx.excluded_paths],
			excluded_ips: [...ctx.excluded_ips],
			included_subdomains: [...ctx.included_subdomains],
			follow_redirects_override: ctx.follow_redirects_override,
			http_protocol: ctx.http_protocol,
			proxy_id: ctx.proxy_id
		};
	}

	async function loadContext(id: string, projectId: string) {
		isLoading = true;
		loadError = null;
		missing = false;
		touchedSecrets.clear();
		try {
			const cached = scanContextsStore.contexts.find((c) => c.id === id);
			if (cached) {
				loaded = cached;
				draft = JSON.parse(JSON.stringify(readToDraft(cached)));
				baseline = JSON.stringify(draft);
				seedKey++;
				openSectionsOnce(id, draft!);
			}
			const fresh = await scanContextsApi.get(id, projectId);
			loaded = fresh;
			if (!hasUnsavedChanges) {
				draft = JSON.parse(JSON.stringify(readToDraft(fresh)));
				baseline = JSON.stringify(draft);
				seedKey++;
				openSectionsOnce(id, draft!);
			}
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) missing = true;
			else loadError = e instanceof Error ? e.message : 'Context not loaded';
		} finally {
			isLoading = false;
		}
	}

	function retryLoad() {
		const project = projectsStore.activeProject;
		if (project && contextId && !isNew) loadContext(contextId, project.id);
	}

	function patchDraft(updates: Partial<Draft>) {
		if (!draft) return;
		draft = { ...draft, ...updates };
	}

	async function handleSave() {
		if (!draft || isSaving || setupRefused) return;
		if (validationIssue) {
			attemptedSave = true;
			toast.error(validationIssue.message);
			if (validationIssue.section === 'identity') {
				nameInputEl?.focus();
				return;
			}
			open[validationIssue.section] = true;
			await tick();
			document.querySelector<HTMLElement>('.ctx-editor .form [aria-invalid="true"]')?.focus();
			return;
		}
		const project = projectsStore.activeProject;
		if (!project) {
			toast.error('No project selected');
			return;
		}

		isSaving = true;
		try {
			if (isNew) {
				const created = await scanContextsStore.createContext(
					project.id,
					buildContextPayload(draft!, touchedSecrets, isAdmin)
				);
				if (created) {
					toast.success('Context created');
					loaded = created;
					draft = JSON.parse(JSON.stringify(readToDraft(created)));
					baseline = JSON.stringify(draft);
					touchedSecrets.clear();
					seedKey++;
					bypassGuard = true;
					goto(ROUTES.context(created.id), { replaceState: true });
				} else {
					toast.error(scanContextsStore.error ?? 'Context not created');
				}
			} else {
				const update: ScanContextUpdate = buildContextPayload(draft!, touchedSecrets, isAdmin);
				const updated = await scanContextsStore.updateContext(contextId!, project.id, update);
				if (updated) {
					loaded = updated;
					draft = JSON.parse(JSON.stringify(readToDraft(updated)));
					baseline = JSON.stringify(draft);
					touchedSecrets.clear();
					seedKey++;
					toast.success('Context saved');
				} else {
					toast.error(scanContextsStore.error ?? 'Context not saved');
				}
			}
		} finally {
			isSaving = false;
		}
	}

	async function handleDuplicate() {
		const project = projectsStore.activeProject;
		if (!project || !contextId || isNew || isDuplicating) return;
		isDuplicating = true;
		try {
			const dup = await scanContextsStore.duplicateContext(contextId, project.id);
			if (dup?.id) {
				toast.success('Context duplicated');
				goto(ROUTES.context(dup.id));
			} else {
				toast.error(scanContextsStore.error ?? 'Context not duplicated');
			}
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Context not duplicated');
		} finally {
			isDuplicating = false;
		}
	}

	async function handleDelete() {
		if (!contextId || isNew) return;
		const project = projectsStore.activeProject;
		isDeleting = true;
		try {
			const ok = await scanContextsStore.deleteContext(contextId, project?.id);
			if (ok) {
				toast.success('Context deleted');
				showDeleteDialog = false;
				bypassGuard = true;
				goto(ROUTES.contexts);
			} else {
				toast.error(scanContextsStore.error ?? 'Context not deleted');
			}
		} catch {
			toast.error('Context not deleted');
		} finally {
			isDeleting = false;
		}
	}
</script>

<svelte:head>
	<title>{pageTitle(isNew ? 'New context' : (loaded?.name ?? routeLabels.contexts))}</title>
</svelte:head>

{#snippet form()}
	<section class="form">
		<ScrollArea class="min-h-0 flex-1">
			<div class="form-body">
				{#if draft}
					<ContextSections
						draft={draft!}
						bind:open
						touched={touchedSecrets}
						onPatch={patchDraft}
						sections={PAGE_SECTIONS}
						{seedKey}
					/>
				{/if}
			</div>
		</ScrollArea>
	</section>
{/snippet}

{#snippet effect()}
	<section class="side">
		<div class="side-head">
			<GitCompare size={13} class="text-muted-foreground" />
			<span class="side-title text-xs">Effect on an engine</span>
			<span class="side-sub text-2xs">Engine settings this context overrides at scan time</span>
		</div>
		<div class="side-body">
			<ContextEffect {draft} />
		</div>
	</section>
{/snippet}

<div class="ctx-editor">
	<h1 class="sr-only">{isNew ? 'New context' : (loaded?.name ?? routeLabels.contexts)}</h1>
	{#if isLoading && !loaded && !isNew}
		<div class="flex flex-col gap-4 p-4" aria-busy="true">
			<div class="flex items-center justify-between gap-3">
				<div class="flex items-center gap-3">
					<Skeleton class="size-8 rounded-md" />
					<Skeleton class="h-6 w-56" />
				</div>
				<Skeleton class="h-8 w-28" />
			</div>
			<Skeleton class="h-9 w-full" />
			<div class="flex min-h-0 flex-1 gap-4">
				<div class="flex min-w-0 flex-1 flex-col gap-3">
					{#each Array(6) as _, i (i)}
						<div class="flex flex-col gap-2 rounded-md border p-3">
							<Skeleton class="h-4 w-40" />
							<Skeleton class="h-3 w-2/3" />
						</div>
					{/each}
				</div>
				<div class="hidden min-w-0 flex-1 flex-col gap-2 lg:flex">
					{#each Array(10) as _, i (i)}
						<Skeleton class="h-3 {i % 3 === 0 ? 'w-2/3' : i % 3 === 1 ? 'w-5/6' : 'w-1/2'}" />
					{/each}
				</div>
			</div>
		</div>
	{:else if missing}
		<EmptyState icon={SearchX} title="Context not found" class="m-6 flex-none">
			<Button variant="outline" size="sm" href={ROUTES.contexts}>
				<ArrowLeft class="size-3.5" />
				{routeLabels.contexts}
			</Button>
		</EmptyState>
	{:else if loadError}
		<EmptyState
			icon={AlertTriangle}
			title="Context not loaded"
			description={loadError}
			class="m-6 flex-none"
		>
			<div class="flex flex-wrap items-center justify-center gap-2">
				<Button variant="outline" size="sm" onclick={retryLoad}>Retry</Button>
				<Button variant="outline" size="sm" href={ROUTES.contexts}>
					<ArrowLeft class="size-3.5" />
					{routeLabels.contexts}
				</Button>
			</div>
		</EmptyState>
	{:else if draft}
		<header class="topbar">
			<div class="left">
				<BackLink iconOnly href={ROUTES.contexts} label={routeLabels.contexts} />
				<Separator orientation="vertical" class="data-[orientation=vertical]:h-[18px]" />
				<Input
					bind:value={draft.name}
					bind:ref={nameInputEl}
					placeholder="Context name"
					aria-label="Context name"
					onkeydown={(e) => e.key === 'Enter' && handleSave()}
					class="h-8 min-w-0 flex-1 px-2 text-sm font-semibold sm:max-w-sm {isNew
						? ''
						: 'border-transparent bg-transparent shadow-none hover:border-input focus-visible:border-input focus-visible:bg-background dark:bg-transparent'}"
				/>
				{#if hasUnsavedChanges}
					<Hint text={isNew ? 'Not saved' : 'Unsaved changes'}>
						{#snippet child(props)}
							<span {...props} class="dot" aria-label="Unsaved changes"></span>
						{/snippet}
					</Hint>
				{/if}
			</div>

			<div class="right">
				{#if !isNew && !setupRefused}
					<DropdownMenu.Root>
						<DropdownMenu.Trigger>
							{#snippet child({ props })}
								<Button {...props} variant="ghost" size="icon-sm" class="h-7 w-7" aria-label="More">
									<MoreHorizontal size={14} />
								</Button>
							{/snippet}
						</DropdownMenu.Trigger>
						<DropdownMenu.Content align="end" class="w-40">
							<DropdownMenu.Item disabled={isDuplicating} onclick={handleDuplicate}>
								<Copy size={13} />
								Duplicate
							</DropdownMenu.Item>
							<DropdownMenu.Separator />
							<DropdownMenu.Item variant="destructive" onclick={() => (showDeleteDialog = true)}>
								<Trash2 size={13} />
								Delete
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Root>
				{/if}

				<ButtonGroup.Root>
					{#if !isNew && may(Feature.SCANS)}
						<Button
							variant="outline"
							size="sm"
							class="h-8 gap-1.5 text-xs"
							onclick={() => (showLaunch = true)}
						>
							<Play size={13} />
							Run
						</Button>
					{/if}
					<Hint text={setupRefused ?? (saveDisabled ? validationIssue?.message : null)}>
						{#snippet child(props)}
							<span {...props} class="inline-flex">
								<LoadingButton
									size="sm"
									variant={isNew || hasUnsavedChanges ? 'default' : 'outline'}
									class="h-8 gap-1.5 text-xs {isNew ? '' : 'rounded-l-none border-l-0'}"
									loading={isSaving}
									loadingLabel="Saving"
									disabled={saveDisabled}
									onclick={handleSave}
								>
									{#if isNew || hasUnsavedChanges}
										<Save size={13} />
										{isNew ? 'Create' : 'Save'}
										<Kbd.Group class="ml-0.5 hidden sm:inline-flex">
											<Kbd.Root class="bg-primary-foreground/15 text-primary-foreground">
												{MOD_KEY}
											</Kbd.Root>
											<Kbd.Root class="bg-primary-foreground/15 text-primary-foreground">
												S
											</Kbd.Root>
										</Kbd.Group>
									{:else}
										<Check size={13} />
										Saved
									{/if}
								</LoadingButton>
							</span>
						{/snippet}
					</Hint>
				</ButtonGroup.Root>
			</div>
		</header>

		<div class="summary text-xs">
			<ContextFacets context={draft} {proxyName} variant="inline" class="min-w-0 flex-1" />
			{#if showIssue && validationIssue}
				<span class="issue"><AlertTriangle size={12} /> {validationIssue.message}</span>
			{:else if nameHint}
				<span class="whitespace-nowrap text-muted-foreground">Name is required.</span>
			{/if}
		</div>

		{#if isNarrow.current}
			<div class="mobile-switch">
				<ToggleGroup.Root
					type="single"
					variant="outline"
					value={mobileView}
					onValueChange={(v) => v && (mobileView = v as 'form' | 'effect')}
					aria-label="Editor view"
				>
					<ToggleGroup.Item value="form" class="gap-1.5 px-3 text-xs">
						<Settings size={13} />
						Settings
					</ToggleGroup.Item>
					<ToggleGroup.Item value="effect" class="gap-1.5 px-3 text-xs">
						<GitCompare size={13} />
						Effect
					</ToggleGroup.Item>
				</ToggleGroup.Root>
			</div>
			<div class="content">
				{#if mobileView === 'form'}
					{@render form()}
				{:else}
					{@render effect()}
				{/if}
			</div>
		{:else}
			<Resizable.PaneGroup
				direction="horizontal"
				autoSaveId={STORAGE_KEYS.contextSplit}
				class="content"
			>
				<Resizable.Pane defaultSize={60} minSize={40} order={1} class="pane">
					{@render form()}
				</Resizable.Pane>
				<Resizable.Handle class="handle" />
				<Resizable.Pane defaultSize={40} minSize={24} order={2} class="pane">
					{@render effect()}
				</Resizable.Pane>
			</Resizable.PaneGroup>
		{/if}

		{#if !isNew && contextId}
			<LaunchDialog bind:open={showLaunch} presetContextId={contextId} />
		{/if}
	{/if}
</div>

{#if !isNew}
	<ConfirmDialog
		destructive
		confirmLabel="Delete"
		loadingLabel="Deleting"
		bind:open={showDeleteDialog}
		title="Delete context"
		description={`Context ${draft?.name ?? ''} is removed.`}
		loading={isDeleting}
		onOpenChange={(open) => (showDeleteDialog = open)}
		onConfirm={handleDelete}
	/>
{/if}

<UnsavedChangesDialog
	bind:open={showLeaveDialog}
	description="Unsaved changes are discarded."
	onOpenChange={(o) => {
		if (!o) cancelLeave();
	}}
	onConfirm={confirmLeave}
/>

<style>
	:global([data-slot='scroll-area-viewport']:has(.ctx-editor) > div) {
		display: block;
		height: 100%;
	}
	:global([data-slot='scroll-area-viewport'] > div > #content:has(.ctx-editor)) {
		height: 100%;
		padding: 0;
	}

	.ctx-editor {
		display: flex;
		flex-direction: column;
		height: 100%;
		min-height: 0;
		overflow: hidden;
	}

	.topbar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px 16px;
		flex-wrap: wrap;
		flex-shrink: 0;
		min-height: 52px;
		padding: 8px 16px;
		border-bottom: 1px solid var(--border);
		background: var(--card);
	}
	.left,
	.right {
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.left {
		flex: 1 1 auto;
	}
	.dot {
		display: inline-block;
		width: 7px;
		height: 7px;
		border-radius: 999px;
		background: var(--primary);
		flex-shrink: 0;
	}

	.summary {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 6px 14px;
		flex-shrink: 0;
		min-height: 36px;
		padding: 6px 16px;
		border-bottom: 1px solid var(--border);
		background: color-mix(in oklch, var(--muted) 45%, var(--background));
	}
	.issue {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		color: var(--destructive);
		white-space: nowrap;
	}

	.mobile-switch {
		display: flex;
		justify-content: center;
		flex-shrink: 0;
		padding: 6px 12px;
		border-bottom: 1px solid var(--border);
	}

	.ctx-editor :global(.content) {
		position: relative;
		display: flex;
		flex: 1;
		min-height: 0;
		overflow: hidden;
	}
	.ctx-editor :global(.pane) {
		display: flex;
		flex-direction: column;
		min-height: 0;
		min-width: 0;
	}
	.ctx-editor :global(.handle) {
		width: 1px;
		background: var(--border);
	}
	.ctx-editor :global(.handle[data-active]) {
		background: var(--primary);
	}

	.form {
		display: flex;
		flex-direction: column;
		flex: 1;
		min-height: 0;
		min-width: 0;
	}
	.form-body {
		max-width: 860px;
		padding: 16px 16px 56px;
	}

	.side {
		display: flex;
		flex-direction: column;
		flex: 1;
		min-height: 0;
		min-width: 0;
		background: var(--card);
	}
	.side-head {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 6px 8px;
		flex-shrink: 0;
		min-height: 36px;
		padding: 6px 14px;
		border-bottom: 1px solid var(--border);
	}
	.side-title {
		font-weight: 600;
	}
	.side-sub {
		color: var(--muted-foreground);
	}
	.side-body {
		flex: 1;
		min-height: 0;
	}
</style>
