<script lang="ts">
	import { plural } from '$lib/utilities/strings';
	import { Feature } from '$lib/config/features';
	import { may, refusal } from '$lib/utilities/features';
	import { TargetType } from '$lib/types/target';
	import { pageTitle } from '$lib/utilities/page-title';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { onMount, untrack } from 'svelte';
	import { page } from '$app/state';
	import { goto, beforeNavigate, replaceState } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import AlertTriangle from '@lucide/svelte/icons/alert-triangle';
	import X from '@lucide/svelte/icons/x';
	import Code2 from '@lucide/svelte/icons/code-2';
	import PanelRightClose from '@lucide/svelte/icons/panel-right-close';
	import PanelRightOpen from '@lucide/svelte/icons/panel-right-open';
	import Search from '@lucide/svelte/icons/search';
	import SearchX from '@lucide/svelte/icons/search-x';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Copy from '@lucide/svelte/icons/copy';
	import Download from '@lucide/svelte/icons/download';
	import IndentIncrease from '@lucide/svelte/icons/indent-increase';
	import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal';
	import Workflow from '@lucide/svelte/icons/workflow';
	import GitCompare from '@lucide/svelte/icons/git-compare';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import EngineAskPanel from '$lib/components/engines/engine-ask-panel.svelte';
	import { EngineAsk } from '$lib/components/engines/engine-ask.svelte';
	import { estateApi } from '$lib/api/ask';
	import Layers from '@lucide/svelte/icons/layers';

	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Toggle } from '$lib/components/ui/toggle';
	import * as Tabs from '$lib/components/ui/tabs';
	import * as Resizable from '$lib/components/ui/resizable';
	import * as InputGroup from '$lib/components/ui/input-group';
	import * as ToggleGroup from '$lib/components/ui/toggle-group';
	import Hint from '$lib/components/hint.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import { ApiError } from '$lib/api/client';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';

	import EngineTopbar from '$lib/components/engines/engine-topbar.svelte';
	import EngineSummaryBar from '$lib/components/engines/engine-summary-bar.svelte';
	import { summarize } from '$lib/utilities/engine-summary';
	import LaunchDialog from '$lib/components/scans/launch/launch-dialog.svelte';
	import StageRow from '$lib/components/engines/stage-row.svelte';
	import YamlPane from '$lib/components/yaml-editor.svelte';
	import EffectPanel from '$lib/components/engines/effect-panel.svelte';
	import ResolvedPanel from '$lib/components/engines/resolved-panel.svelte';
	import DiffPanel from '$lib/components/engines/diff-panel.svelte';
	import ToolOptionsPanel from '$lib/components/engines/tool-options-panel.svelte';
	import TransportPanel from '$lib/components/engines/transport-panel.svelte';

	import { scanEnginesStore } from '$lib/stores/scan-engines.svelte';
	import { engineCatalogStore } from '$lib/stores/engine-catalog.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { breadcrumbStore } from '$lib/stores/breadcrumbs.svelte';
	import { auth } from '$lib/stores/auth.svelte';
	import { scanEnginesApi } from '$lib/api/scan-engines';
	import { IsMobile } from '$lib/hooks/is-mobile.svelte';
	import { ROUTES, routeLabels } from '$lib/config/routes';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import type { IconComponent } from '$lib/config/icons';
	import { downloadBlob } from '$lib/utilities/download';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { CAPABILITY, SUPPORT } from '$lib/utilities/launch-plan';
	import type {
		Intensity,
		ScanEngine,
		StageCatalogEntry,
		StageConfig,
		TransportOverrides
	} from '$lib/types/scan-engine';
	import { hasCustomTransport, PASSIVE_INTENSITY } from '$lib/types/scan-engine';
	import type { PreviewPhase } from '$lib/types/scan';
	import {
		engineToYaml,
		parse,
		validate,
		formatYaml,
		setStageField as yamlSetStageField,
		deleteStage as yamlDeleteStage,
		pruneEmptyStages,
		draftFromDoc,
		overridesOf,
		stageAtOffset,
		type YamlIssue
	} from '$lib/utilities/engine-yaml';

	const PREVIEW_DEBOUNCE_MS = 250;

	type SideTab = 'yaml' | 'pipeline' | 'resolved' | 'diff';
	const SIDE_TABS: { key: SideTab; label: string; icon: IconComponent }[] = [
		{ key: 'yaml', label: 'engine.yaml', icon: Code2 },
		{ key: 'pipeline', label: 'Pipeline', icon: Workflow },
		{ key: 'resolved', label: 'Resolved', icon: Layers },
		{ key: 'diff', label: 'Diff', icon: GitCompare }
	];

	const engineId = $derived(page.params.id);
	const isNarrow = new IsMobile(1100);

	let engine = $state<ScanEngine | null>(null);
	let yamlSource = $state('');
	let isLoading = $state(false);
	let loadError = $state<string | null>(null);
	let missing = $state(false);
	let isSaving = $state(false);
	let saveError = $state<string | null>(null);

	let openStages = $state<Record<string, boolean>>({});
	let showToolOptions = $state(false);
	let showLaunch = $state(false);
	let pendingToolOptions = $state<Record<string, string> | null>(null);
	let showTransport = $state(false);
	let pendingTransport = $state<TransportOverrides | null>(null);
	let presetRates = $state<Record<string, number>>({});
	let presetThreads = $state<Record<string, number>>({});
	let showDeleteDialog = $state(false);
	let isDeleting = $state(false);
	let showLeaveDialog = $state(false);
	let paneVisible = $state(true);
	let ask = $state.raw<EngineAsk | null>(null);
	let askDefaultFor = $state<string>();
	let askSelected = $state(false);
	const askOpen = $derived(ask !== null && askSelected);
	const showSidePane = $derived(paneVisible || askOpen);
	let sideTab = $state<SideTab>('yaml');
	let mobileView = $state<'stages' | 'code'>('stages');
	let pendingNav: (() => void) | null = $state(null);
	let allowNavigation = $state(false);
	let filter = $state('');
	let modifiedOnly = $state(false);
	let activeStage = $state<string | null>(null);
	let revealToken = $state(0);

	let lensTargetType = $state<string>(TargetType.DOMAIN);
	let previewPhases = $state<PreviewPhase[]>([]);
	let resolvedStages = $state<Record<string, StageConfig>>({});
	let previewWarnings = $state<string[]>([]);
	let previewLoading = $state(false);
	let previewError = $state<string | null>(null);

	const catalog = $derived(engineCatalogStore.catalog);
	const catalogStages = $derived(engineCatalogStore.stages);
	const doc = $derived(yamlSource ? parse(yamlSource) : null);
	const issues = $derived<YamlIssue[]>(doc ? validate(yamlSource, doc, catalog) : []);
	const errorCount = $derived(issues.filter((i) => i.severity === 'error').length);
	const parsed = $derived(doc && !doc.errors.length ? draftFromDoc(doc) : null);
	const askBlocked = $derived(
		errorCount || !parsed ? 'Fix the YAML errors to ask.' : isSaving ? 'Saving the engine.' : null
	);
	const stageCounts = $derived.by(() => {
		if (!parsed || !catalogStages.length) return null;
		const summary = summarize(parsed.stages ?? {}, catalogStages, parsed.intensity);
		return { active: summary.activeStages, total: summary.totalStages };
	});

	const draft = $derived.by<ScanEngine | null>(() => {
		if (!engine || !parsed) return null;
		return {
			...engine,
			name: parsed.name,
			description: parsed.description,
			intensity: parsed.intensity as Intensity,
			stages: parsed.stages
		};
	});

	const savedYaml = $derived(engine ? (engine.yaml_source ?? engineToYaml(engine, catalog)) : '');
	const currentTransport = $derived(pendingTransport ?? engine?.transport_overrides ?? {});
	const hasUnsavedChanges = $derived(
		Boolean(engine) &&
			Boolean(yamlSource) &&
			(yamlSource !== savedYaml || pendingToolOptions !== null || pendingTransport !== null)
	);

	const stageStates = $derived(
		Object.fromEntries(
			catalogStages.map((s) => [
				s.name,
				Boolean(parsed?.stages?.[s.name]?.enabled ?? s.defaults.enabled)
			])
		)
	);

	const modifiedCount = $derived(
		catalogStages.filter(
			(s) => Object.keys(overridesOf(parsed?.stages?.[s.name] ?? {}, s.defaults)).length > 0
		).length
	);

	function matches(stage: StageCatalogEntry): boolean {
		const term = filter.trim().toLowerCase();
		if (
			modifiedOnly &&
			!Object.keys(overridesOf(parsed?.stages?.[stage.name] ?? {}, stage.defaults)).length
		) {
			return false;
		}
		if (!term) return true;
		return (
			stage.title.toLowerCase().includes(term) ||
			stage.name.includes(term) ||
			stage.tools.some((t) => t.includes(term)) ||
			stage.fields.some((f) => f.name.includes(term) || f.title.toLowerCase().includes(term))
		);
	}

	const checksByHost = $derived.by(() => {
		const out: Record<string, StageCatalogEntry[]> = {};
		for (const s of catalogStages) if (s.check_of) (out[s.check_of] ??= []).push(s);
		return out;
	});

	function hostMatches(stage: StageCatalogEntry): boolean {
		return matches(stage) || (checksByHost[stage.name] ?? []).some(matches);
	}

	function keptSeverities(stage: StageCatalogEntry): string[] | null {
		if (!stage.check_of || blockedByIntensity(stage.check_of)) return null;
		const host = engineCatalogStore.stage(stage.check_of);
		const config = stageConfig(stage.check_of);
		if (!(config.enabled ?? host?.defaults.enabled)) return null;
		return (config.severities ?? host?.defaults.severities ?? []) as string[];
	}

	const stagesByGroup = $derived.by(() =>
		engineCatalogStore.byGroup().map((group) => {
			const listed = group.stages.filter((s) => !s.check_of);
			const capabilities = listed.filter((s) => s.role === CAPABILITY && hostMatches(s));
			const support = listed.filter((s) => s.role === SUPPORT && hostMatches(s));
			return {
				key: group.key,
				label: group.label,
				capabilities,
				active: support.filter((s) => s.touches_target && !s.always_on),
				automatic: support.filter(
					(s) => (!s.touches_target || s.always_on) && !blockedByIntensity(s.name)
				)
			};
		})
	);

	const visibleGroups = $derived(
		stagesByGroup.filter((g) => g.capabilities.length || g.active.length || g.automatic.length)
	);

	function stageConfig(name: string): StageConfig {
		return parsed?.stages?.[name] ?? {};
	}

	function blockedByIntensity(stageName: string): boolean {
		if (parsed?.intensity !== PASSIVE_INTENSITY) return false;
		const stage = engineCatalogStore.stage(stageName);
		return Boolean(stage?.touches_target && !stage?.passive_capable);
	}

	function editDoc(mutate: (d: ReturnType<typeof parse>) => void) {
		if (!yamlSource) return;
		const next = parse(yamlSource);
		mutate(next);
		pruneEmptyStages(next);
		yamlSource = String(next);
	}

	function setStageField(stageName: string, field: string, value: unknown) {
		editDoc((d) => yamlSetStageField(d, stageName, field, value));
		flashStage(stageName);
	}

	function toggleStageFromGutter(stageName: string) {
		if (catalog?.stages.find((s) => s.name === stageName)?.always_on) return;
		const current = stageStates[stageName] ?? true;
		editDoc((d) => yamlSetStageField(d, stageName, 'enabled', !current));
		activeStage = stageName;
	}

	function resetStage(stageName: string) {
		editDoc((d) => yamlDeleteStage(d, stageName));
		activeStage = stageName;
	}

	function flashStage(stageName: string) {
		activeStage = stageName;
		revealToken++;
	}

	function handleCursorMove(offset: number) {
		if (!doc) return;
		const hit = stageAtOffset(doc, offset);
		if (hit && hit !== activeStage) activeStage = hit;
	}

	$effect(() => {
		untrack(() => engineCatalogStore.fetch());
	});

	$effect(() => {
		const project = projectsStore.activeProject;
		const id = engineId;
		if (!project || !id) return;
		if (id === 'new') {
			untrack(() => goto(ROUTES.newEngine(), { replaceState: true }));
			return;
		}
		untrack(() => loadEngine(id, project.id));
	});

	$effect(() => {
		const current = engine;
		if (!current) return;
		breadcrumbStore.set(current.id, current.name);
		return () => breadcrumbStore.remove(current.id);
	});

	$effect(() => {
		const ready = engineCatalogStore.hasFetched;
		const loaded = engine;
		untrack(() => {
			if (ready && loaded && !yamlSource) {
				yamlSource = loaded.yaml_source ?? engineToYaml(loaded, engineCatalogStore.catalog);
			}
		});
	});

	$effect(() => {
		const stages = parsed?.stages;
		const intensity = parsed?.intensity;
		const target = lensTargetType;
		const transport = currentTransport;
		if (!stages || !engineCatalogStore.hasFetched) return;
		const timer = setTimeout(
			() => refreshPreview(target, intensity as Intensity, stages, transport),
			PREVIEW_DEBOUNCE_MS
		);
		return () => clearTimeout(timer);
	});

	let previewToken = 0;
	async function refreshPreview(
		target_type: string,
		intensity: Intensity,
		stages: Record<string, StageConfig>,
		transport_overrides: TransportOverrides
	) {
		const token = ++previewToken;
		previewLoading = true;
		previewError = null;
		try {
			const result = await scanEnginesApi.preview({
				target_type,
				intensity,
				stages,
				transport_overrides
			});
			if (token === previewToken) {
				previewPhases = result.phases;
				resolvedStages = result.resolved_stages;
				previewWarnings = result.warnings;
				presetRates = result.resolved.preset_rates ?? {};
				presetThreads = result.resolved.preset_threads ?? {};
			}
		} catch (e) {
			if (token === previewToken) {
				previewError = e instanceof Error ? e.message : 'Preview unavailable';
			}
		} finally {
			if (token === previewToken) previewLoading = false;
		}
	}

	async function loadEngine(id: string, projectId: string) {
		isLoading = true;
		loadError = null;
		missing = false;
		try {
			const fresh = await scanEnginesApi.get(id, projectId);
			if (engine && engine.id !== fresh.id) {
				yamlSource = '';
				pendingToolOptions = null;
				pendingTransport = null;
				saveError = null;
			}
			engine = fresh;
			if (!yamlSource && engineCatalogStore.hasFetched) {
				yamlSource = fresh.yaml_source ?? engineToYaml(fresh, engineCatalogStore.catalog);
			}
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) missing = true;
			else loadError = e instanceof Error ? e.message : 'Engine not loaded';
		} finally {
			isLoading = false;
		}
	}

	function retryLoad() {
		const project = projectsStore.activeProject;
		if (project && engineId && engineId !== 'new') loadEngine(engineId, project.id);
	}

	async function handleSave() {
		if (!draft || isSaving || refusal(Feature.SCAN_SETUP)) return;
		const project = projectsStore.activeProject;
		if (!project) {
			toast.error('No project selected');
			return;
		}
		if (errorCount) {
			saveError = `Fix ${plural(errorCount, 'error')} before saving.`;
			toast.error(saveError);
			return;
		}
		if (!draft.name.trim()) {
			saveError = 'Enter an engine name before saving.';
			toast.error(saveError);
			return;
		}

		isSaving = true;
		saveError = null;
		try {
			const updated = await scanEnginesStore.updateEngine(draft.id, project.id, {
				name: draft.name,
				description: draft.description,
				intensity: draft.intensity,
				stages: draft.stages,
				yaml_source: yamlSource,
				tool_options: pendingToolOptions ?? draft.tool_options,
				transport_overrides: pendingTransport ?? draft.transport_overrides ?? {}
			});
			if (updated) {
				engine = updated;
				pendingToolOptions = null;
				pendingTransport = null;
				toast.success('Engine saved');
			} else {
				saveError = scanEnginesStore.error ?? 'Engine not saved';
				toast.error(saveError);
			}
		} finally {
			isSaving = false;
		}
	}

	function setIntensity(intensity: Intensity) {
		editDoc((d) => d.set('intensity', intensity));
	}

	function setName(name: string) {
		editDoc((d) => d.set('name', name));
	}

	function setToolOptions(tool_options: Record<string, string>) {
		if (engine) engine = { ...engine, tool_options };
		pendingToolOptions = tool_options;
	}

	function canonTransport(o: TransportOverrides): string {
		return JSON.stringify(
			Object.keys(o)
				.sort()
				.map((k) => [k, o[k]?.rate ?? null, o[k]?.threads ?? null])
		);
	}

	function setTransport(transport_overrides: TransportOverrides) {
		const saved = canonTransport(engine?.transport_overrides ?? {});
		pendingTransport = canonTransport(transport_overrides) === saved ? null : transport_overrides;
	}

	function handleExportYaml() {
		downloadBlob(`${draft?.name || 'engine'}.yaml`, yamlSource, 'text/yaml');
		toast.success('YAML exported');
	}

	async function handleCopyYaml() {
		const ok = await writeClipboard(yamlSource);
		if (ok) toast.success('YAML copied');
		else toast.error('YAML not copied');
	}

	function handleFormatYaml() {
		const next = formatYaml(yamlSource);
		if (next === yamlSource) toast.message('No formatting changes');
		else yamlSource = next;
	}

	async function handleDuplicate() {
		const project = projectsStore.activeProject;
		if (!project || !draft) return;
		const copy = await scanEnginesStore.duplicateEngine(draft.id, project.id);
		if (copy?.id) {
			toast.success('Engine duplicated');
			goto(ROUTES.engine(copy.id));
		} else {
			toast.error(scanEnginesStore.error ?? 'Engine not duplicated');
		}
	}

	async function confirmDelete() {
		if (!draft) return;
		isDeleting = true;
		try {
			const ok = await scanEnginesStore.deleteEngine(draft.id, draft.project_id);
			if (ok) {
				toast.success('Engine deleted');
				showDeleteDialog = false;
				allowNavigation = true;
				goto(ROUTES.engines);
			} else {
				toast.error(scanEnginesStore.error ?? 'Engine not deleted');
			}
		} finally {
			isDeleting = false;
		}
	}

	function toggleSidePane() {
		askDefaultFor = undefined;
		paneVisible = !showSidePane;
		askSelected = false;
		localStorage.setItem(STORAGE_KEYS.engineSidePane, String(paneVisible));
	}

	function setSideTab(value: string) {
		askDefaultFor = undefined;
		askSelected = value === 'ask';
		if (askSelected) return;
		paneVisible = true;
		sideTab = value as SideTab;
		localStorage.setItem(STORAGE_KEYS.engineSideTab, sideTab);
	}

	function setMobileView(value: string) {
		if (!value) return;
		askDefaultFor = undefined;
		askSelected = value === 'ask';
		if (value === 'code' || value === 'stages') mobileView = value;
	}

	$effect(() => {
		const id = engineId;
		askSelected = false;
		ask = null;
		if (!may(Feature.AI) || !may(Feature.SCAN_SETUP) || !id || id === 'new') return;
		let active = true;
		let session: EngineAsk | undefined;
		void estateApi
			.status()
			.then(({ available }) => {
				if (!active || !available) return;
				session = new EngineAsk();
				ask = session;
				askSelected = askDefaultFor === id && !hasUnsavedChanges;
				askDefaultFor = undefined;
			})
			.catch(() => {
				if (active) askDefaultFor = undefined;
			});
		return () => {
			active = false;
			session?.cancel();
		};
	});

	function setLensTargetType(value: string) {
		lensTargetType = value;
		localStorage.setItem(STORAGE_KEYS.engineLensTargetType, value);
	}

	beforeNavigate((nav) => {
		if (allowNavigation) {
			allowNavigation = false;
			return;
		}
		if (!hasUnsavedChanges || pendingNav) return;
		if (nav.willUnload) return;
		nav.cancel();
		pendingNav = () => {
			allowNavigation = true;
			if (nav.to) goto(nav.to.url);
		};
		showLeaveDialog = true;
	});

	onMount(() => {
		if (page.state.createdEngine && page.state.createdEngine === engineId) {
			askDefaultFor = engineId;
			const state = { ...page.state };
			delete state.createdEngine;
			replaceState(page.url, state);
		}
		const storedLens = localStorage.getItem(STORAGE_KEYS.engineLensTargetType);
		if (storedLens) lensTargetType = storedLens;
		const storedPane = localStorage.getItem(STORAGE_KEYS.engineSidePane);
		if (storedPane !== null) paneVisible = storedPane === 'true';
		const storedTab = localStorage.getItem(STORAGE_KEYS.engineSideTab);
		if (storedTab && SIDE_TABS.some((t) => t.key === storedTab)) sideTab = storedTab as SideTab;

		const onKey = (e: KeyboardEvent) => {
			if ((e.metaKey || e.ctrlKey) && e.key === 's') {
				e.preventDefault();
				handleSave();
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
</script>

<svelte:head><title>{pageTitle(engine?.name ?? routeLabels.engines)}</title></svelte:head>

{#snippet stageRow(stage: StageCatalogEntry, support: boolean)}
	<StageRow
		{stage}
		config={stageConfig(stage.name)}
		open={openStages[stage.name] ?? false}
		active={activeStage === stage.name}
		applicable={stage.applies_to.includes(lensTargetType)}
		blockedByIntensity={blockedByIntensity(stage.name)}
		{lensTargetType}
		{support}
		keptSeverities={keptSeverities(stage)}
		checks={checksByHost[stage.name]?.length ? hostChecks : undefined}
		onToggleOpen={() => {
			openStages = { ...openStages, [stage.name]: !openStages[stage.name] };
			flashStage(stage.name);
		}}
		onChange={(field, value) => setStageField(stage.name, field, value)}
		onReset={() => resetStage(stage.name)}
	/>
{/snippet}

{#snippet hostChecks(name: string)}
	{#each checksByHost[name] as check (check.name)}
		{@render stageRow(check, true)}
	{/each}
{/snippet}

{#snippet controls()}
	<section class="controls">
		<div class="toolbar">
			<InputGroup.Root
				class="h-7 min-w-0 flex-1 rounded-md border-0 bg-transparent shadow-none dark:bg-transparent"
			>
				<InputGroup.Addon class="text-muted-foreground">
					<Search />
				</InputGroup.Addon>
				<InputGroup.Input
					bind:value={filter}
					placeholder="Filter stages, tools, settings…"
					aria-label="Filter stages, tools and settings"
					class="h-7 text-xs"
				/>
			</InputGroup.Root>
			<Toggle
				size="sm"
				variant="outline"
				pressed={modifiedOnly}
				onPressedChange={(v) => (modifiedOnly = v)}
				class="h-7 gap-1.5 px-2 text-2xs"
				aria-label="Show only modified stages"
			>
				Modified
				{#if modifiedCount}
					<span class="count text-2xs">{modifiedCount}</span>
				{/if}
			</Toggle>
			{#if !isNarrow.current}
				<Hint text="{showSidePane ? 'Hide' : 'Show'} code panel">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon-sm"
							class="h-7 w-7 text-muted-foreground"
							onclick={toggleSidePane}
							aria-label="{showSidePane ? 'Hide' : 'Show'} code panel"
						>
							{#if showSidePane}<PanelRightClose size={14} />{:else}<PanelRightOpen
									size={14}
								/>{/if}
						</Button>
					{/snippet}
				</Hint>
			{/if}
		</div>

		<ScrollArea class="min-h-0 flex-1">
			<div class="stages">
				{#if !parsed}
					<p class="none text-xs">The YAML has a syntax error. Fix it in the editor.</p>
				{:else if visibleGroups.length === 0}
					<EmptyState icon={SearchX} title="No stages match" compact>
						<Button
							variant="outline"
							size="sm"
							onclick={() => {
								filter = '';
								modifiedOnly = false;
							}}
						>
							Clear filter
						</Button>
					</EmptyState>
				{/if}

				{#if parsed}
					{#each visibleGroups as group (group.key)}
						{@const on = group.capabilities.filter((s) => stageStates[s.name]).length}
						<div class="group">
							<header class="group-head">
								<h2 class="text-2xs">{group.label}</h2>
								{#if group.capabilities.length}
									<span class="group-count text-2xs">{on}/{group.capabilities.length} on</span>
								{/if}
							</header>
							<div class="group-body">
								{#each group.capabilities as stage (stage.name)}
									{@render stageRow(stage, false)}
								{/each}
								{#if group.active.length}
									<h3 class="supporting text-2xs">Supporting</h3>
								{/if}
								{#each group.active as stage (stage.name)}
									{@render stageRow(stage, true)}
								{/each}
								{#if group.automatic.length}
									<p class="automatic text-2xs">
										Runs automatically: {group.automatic.map((s) => s.title).join(', ')}
									</p>
								{/if}
							</div>
						</div>
					{/each}
				{/if}
			</div>
		</ScrollArea>
	</section>
{/snippet}

{#snippet askPanel()}
	{#if ask}
		<EngineAskPanel
			{ask}
			bind:source={yamlSource}
			current={parsed}
			{catalog}
			blocked={askBlocked}
		/>
	{/if}
{/snippet}

{#snippet side()}
	<section class="side">
		<Tabs.Root value={askOpen ? 'ask' : sideTab} onValueChange={setSideTab} class="side-tabs">
			<div class="side-head">
				<Tabs.List variant="line" class="gap-0">
					{#if ask && !isNarrow.current}
						<Tabs.Trigger value="ask" class="flex-none gap-1.5 px-2 text-xs">
							<Sparkles class="size-3.5 text-primary" /> Ask AI
						</Tabs.Trigger>
					{/if}
					{#each SIDE_TABS as tab (tab.key)}
						<Hint text={tab.label}>
							{#snippet child(props)}
								<Tabs.Trigger
									{...props}
									value={tab.key}
									aria-label={tab.label}
									class="editor-tab flex-none px-2 text-xs"
								>
									<tab.icon class="size-3.5" />
									<span class={tab.key === 'yaml' ? 'font-mono' : ''}>{tab.label}</span>
									{#if tab.key === 'yaml' && hasUnsavedChanges}
										<span class="tab-dot" aria-label="Unsaved changes"></span>
									{/if}
								</Tabs.Trigger>
							{/snippet}
						</Hint>
					{/each}
				</Tabs.List>

				{#if sideTab === 'yaml' && !askOpen}
					<div class="side-actions">
						<Hint text="Format document">
							{#snippet child(props)}
								<Button
									{...props}
									variant="ghost"
									size="icon-sm"
									class="h-7 w-7 text-muted-foreground"
									onclick={handleFormatYaml}
									aria-label="Format document"
								>
									<IndentIncrease size={13} />
								</Button>
							{/snippet}
						</Hint>
						<Hint text="Copy YAML">
							{#snippet child(props)}
								<Button
									{...props}
									variant="ghost"
									size="icon-sm"
									class="h-7 w-7 text-muted-foreground"
									onclick={handleCopyYaml}
									aria-label="Copy YAML"
								>
									<Copy size={13} />
								</Button>
							{/snippet}
						</Hint>
						<Hint text="Download .yaml">
							{#snippet child(props)}
								<Button
									{...props}
									variant="ghost"
									size="icon-sm"
									class="h-7 w-7 text-muted-foreground"
									onclick={handleExportYaml}
									aria-label="Download YAML"
								>
									<Download size={13} />
								</Button>
							{/snippet}
						</Hint>
					</div>
				{/if}
			</div>

			{#if ask && !isNarrow.current}
				<Tabs.Content value="ask" class="side-body">
					{@render askPanel()}
				</Tabs.Content>
			{/if}
			<Tabs.Content value="yaml" class="side-body">
				<YamlPane
					value={yamlSource}
					saveHint
					{issues}
					{activeStage}
					{stageStates}
					reveal={revealToken}
					onChange={(next) => (yamlSource = next)}
					onCursorMove={handleCursorMove}
					onToggleStage={toggleStageFromGutter}
				/>
			</Tabs.Content>

			<Tabs.Content value="pipeline" class="side-body">
				<EffectPanel
					phases={previewPhases}
					stages={catalogStages}
					isLoading={previewLoading}
					error={previewError}
				/>
			</Tabs.Content>

			<Tabs.Content value="resolved" class="side-body">
				<ResolvedPanel
					resolved={resolvedStages}
					warnings={previewWarnings}
					targetType={lensTargetType}
					isLoading={previewLoading}
					error={previewError}
				/>
			</Tabs.Content>

			<Tabs.Content value="diff" class="side-body">
				<DiffPanel stages={parsed?.stages ?? {}} {catalog} />
			</Tabs.Content>
		</Tabs.Root>
	</section>
{/snippet}

<div class="editor">
	<h1 class="sr-only">{engine?.name ?? routeLabels.engines}</h1>
	{#if isLoading && !engine}
		<div class="flex flex-col gap-4 p-4" aria-busy="true">
			<div class="flex items-center justify-between gap-3">
				<div class="flex items-center gap-3">
					<Skeleton class="size-8 rounded-md" />
					<Skeleton class="h-6 w-56" />
				</div>
				<div class="flex gap-2">
					<Skeleton class="h-8 w-24" />
					<Skeleton class="h-8 w-20" />
				</div>
			</div>
			<Skeleton class="h-10 w-full" />
			<div class="flex min-h-0 flex-1 gap-4">
				<div class="flex min-w-0 flex-1 flex-col gap-3">
					{#each Array(7) as _, i (i)}
						<div class="flex flex-col gap-2 rounded-md border p-3">
							<Skeleton class="h-4 w-40" />
							<Skeleton class="h-3 w-full" />
						</div>
					{/each}
				</div>
				<div class="hidden min-w-0 flex-1 flex-col gap-2 lg:flex">
					{#each Array(16) as _, i (i)}
						<Skeleton class="h-3 {i % 3 === 0 ? 'w-2/3' : i % 3 === 1 ? 'w-5/6' : 'w-1/2'}" />
					{/each}
				</div>
			</div>
		</div>
	{:else if missing}
		<EmptyState icon={SearchX} title="Engine not found" class="m-6 flex-none">
			<Button variant="outline" size="sm" href={ROUTES.engines}>
				<ArrowLeft class="size-3.5" />
				{routeLabels.engines}
			</Button>
		</EmptyState>
	{:else if loadError}
		<EmptyState
			icon={AlertTriangle}
			title="Engine not loaded"
			description={loadError}
			class="m-6 flex-none"
		>
			<div class="flex flex-wrap items-center justify-center gap-2">
				<Button variant="outline" size="sm" onclick={retryLoad}>Retry</Button>
				<Button variant="outline" size="sm" href={ROUTES.engines}>
					<ArrowLeft class="size-3.5" />
					{routeLabels.engines}
				</Button>
			</div>
		</EmptyState>
	{:else if engine}
		<EngineTopbar
			engine={draft ?? engine}
			{isSaving}
			{hasUnsavedChanges}
			{errorCount}
			onSave={handleSave}
			onNameChange={setName}
			onIntensityChange={setIntensity}
			custom={hasCustomTransport(currentTransport)}
			onToolOptions={() => (showToolOptions = true)}
			onRates={() => (showTransport = true)}
			onRun={() => (showLaunch = true)}
			onDuplicate={handleDuplicate}
			onDelete={() => (showDeleteDialog = true)}
			onExportYaml={handleExportYaml}
		/>

		<EngineSummaryBar
			targetType={lensTargetType}
			targetTypes={engineCatalogStore.targetTypes}
			phases={previewPhases}
			warnings={previewWarnings}
			stages={catalogStages}
			isLoading={previewLoading}
			error={previewError}
			counts={stageCounts}
			onTargetTypeChange={setLensTargetType}
		/>

		{#if saveError}
			<div class="save-error text-xs" role="alert">
				<AlertTriangle size={13} class="shrink-0" />
				<span class="min-w-0 flex-1 wrap-anywhere">{saveError}</span>
				<Button
					variant="ghost"
					size="icon"
					class="size-7"
					aria-label="Dismiss"
					onclick={() => (saveError = null)}
				>
					<X class="size-3.5" />
				</Button>
			</div>
		{/if}

		{#if isNarrow.current}
			<div class="mobile-switch">
				<ToggleGroup.Root
					type="single"
					variant="outline"
					value={askOpen ? 'ask' : mobileView}
					onValueChange={setMobileView}
					aria-label="Editor view"
				>
					<ToggleGroup.Item value="stages" class="gap-1.5 px-3 text-xs">
						<SlidersHorizontal size={13} />
						Stages
					</ToggleGroup.Item>
					<ToggleGroup.Item value="code" class="gap-1.5 px-3 text-xs">
						<Code2 size={13} />
						Code
					</ToggleGroup.Item>
					{#if ask}
						<ToggleGroup.Item value="ask" class="gap-1.5 px-3 text-xs">
							<Sparkles class="size-3.5 text-primary" /> Ask AI
						</ToggleGroup.Item>
					{/if}
				</ToggleGroup.Root>
			</div>
			<div class="content">
				{#if askOpen}
					{@render askPanel()}
				{:else if mobileView === 'stages'}
					{@render controls()}
				{:else}
					{@render side()}
				{/if}
			</div>
		{:else}
			<Resizable.PaneGroup
				direction="horizontal"
				autoSaveId={STORAGE_KEYS.engineSplit}
				class="content"
			>
				<Resizable.Pane defaultSize={52} minSize={32} order={1} class="pane">
					{@render controls()}
				</Resizable.Pane>
				{#if showSidePane}
					<Resizable.Handle class="handle" />
					<Resizable.Pane defaultSize={48} minSize={28} order={2} class="pane">
						{@render side()}
					</Resizable.Pane>
				{/if}
			</Resizable.PaneGroup>
		{/if}

		<LaunchDialog bind:open={showLaunch} presetEngineId={engine.id} />

		<ToolOptionsPanel
			open={showToolOptions}
			toolOptions={draft?.tool_options ?? {}}
			tools={engineCatalogStore.toolOptions}
			readonly={!auth.user?.is_superuser}
			onOpenChange={(o) => (showToolOptions = o)}
			onChange={setToolOptions}
		/>

		<TransportPanel
			open={showTransport}
			intensity={(draft ?? engine).intensity}
			overrides={currentTransport}
			rateTools={engineCatalogStore.catalog?.rate_tools ?? []}
			{presetRates}
			{presetThreads}
			onOpenChange={(o) => (showTransport = o)}
			onChange={setTransport}
		/>
	{/if}
</div>

<ConfirmDialog
	destructive
	confirmLabel="Delete"
	loadingLabel="Deleting"
	bind:open={showDeleteDialog}
	title="Delete engine"
	description={`Engine ${draft?.name ?? ''} is removed.`}
	loading={isDeleting}
	onOpenChange={(open) => (showDeleteDialog = open)}
	onConfirm={confirmDelete}
/>

<UnsavedChangesDialog
	bind:open={showLeaveDialog}
	title="Discard changes"
	description="Unsaved changes are discarded."
	confirmLabel="Discard"
	cancelLabel="Keep editing"
	onOpenChange={(o) => {
		showLeaveDialog = o;
		if (!o) pendingNav = null;
	}}
	onConfirm={() => {
		showLeaveDialog = false;
		const resume = pendingNav;
		pendingNav = null;
		allowNavigation = true;
		resume?.();
	}}
/>

<style>
	:global([data-slot='scroll-area-viewport']:has(.editor) > div) {
		display: block;
		height: 100%;
	}
	:global([data-slot='scroll-area-viewport'] > div > #content:has(.editor)) {
		height: 100%;
		padding: 0;
	}

	.editor {
		display: flex;
		flex-direction: column;
		height: 100%;
		min-height: 0;
		overflow: hidden;
	}

	.save-error {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-shrink: 0;
		padding: 3px 12px;
		background: color-mix(in oklch, var(--destructive) 8%, var(--card));
		border-bottom: 1px solid color-mix(in oklch, var(--destructive) 30%, var(--border));
		color: var(--destructive);
		font-weight: 500;
	}

	.mobile-switch {
		display: flex;
		justify-content: center;
		flex-shrink: 0;
		padding: 6px 12px;
		border-bottom: 1px solid var(--border);
	}

	.editor :global(.content) {
		position: relative;
		display: flex;
		flex: 1;
		min-height: 0;
		overflow: hidden;
	}
	.editor :global(.pane) {
		display: flex;
		flex-direction: column;
		min-height: 0;
		min-width: 0;
	}
	.editor :global(.handle) {
		width: 1px;
		background: var(--border);
	}
	.editor :global(.handle[data-active]) {
		background: var(--primary);
	}

	.controls {
		display: flex;
		flex-direction: column;
		flex: 1;
		min-height: 0;
		min-width: 0;
	}

	.toolbar {
		display: flex;
		align-items: center;
		gap: 6px;
		flex-shrink: 0;
		padding: 5px 8px 5px 6px;
		border-bottom: 1px solid var(--border);
	}
	.count {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-width: 16px;
		height: 16px;
		padding: 0 4px;
		border-radius: 999px;
		background: var(--primary);
		color: var(--primary-foreground);
		font-variant-numeric: tabular-nums;
	}

	.stages {
		max-width: 820px;
		padding: 16px 16px 56px;
	}
	.none {
		color: var(--muted-foreground);
		padding: 8px 2px;
	}

	.group + .group {
		margin-top: 14px;
	}
	.group-head {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 10px;
		padding: 2px 2px 8px 12px;
	}
	.group-head h2 {
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		color: var(--muted-foreground);
	}
	.group-count {
		color: var(--muted-foreground);
		font-variant-numeric: tabular-nums;
	}
	.group-body {
		position: relative;
		border: 1px solid var(--border);
		border-radius: 0.7rem;
		background: var(--card);
		overflow: hidden;
	}
	.supporting {
		padding: calc(var(--spacing) * 2) calc(var(--spacing) * 3.5) calc(var(--spacing) * 1.5);
		border-bottom: 1px solid var(--border);
		background: color-mix(in oklch, var(--muted) 30%, transparent);
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.025em;
		color: var(--muted-foreground);
	}
	.automatic {
		padding: 8px 14px 9px 32px;
		color: var(--muted-foreground);
		background: color-mix(in oklch, var(--muted) 30%, transparent);
	}

	.side {
		display: flex;
		flex-direction: column;
		flex: 1;
		min-height: 0;
		min-width: 0;
		background: var(--card);
	}
	.side :global(.side-tabs) {
		display: flex;
		flex-direction: column;
		min-height: 0;
		flex: 1;
		gap: 0;
	}
	.side-head {
		container-type: inline-size;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		flex-shrink: 0;
		padding: 0 6px 0 4px;
		border-bottom: 1px solid var(--border);
	}
	@container (max-width: 560px) {
		.side-head :global(.editor-tab svg) {
			display: none;
		}
	}
	@container (max-width: 460px) {
		.side-head :global(.editor-tab svg) {
			display: block;
		}
		.side-head :global(.editor-tab span:not(.tab-dot)) {
			display: none;
		}
	}
	@container (max-width: 325px) {
		.side-head :global(.editor-tab) {
			padding-inline: 4px;
		}
	}
	.side-actions {
		display: flex;
		align-items: center;
		gap: 1px;
	}
	.side :global(.side-body) {
		flex: 1;
		min-height: 0;
		overflow: hidden;
		margin: 0;
	}
	.tab-dot {
		display: inline-block;
		width: 6px;
		height: 6px;
		border-radius: 999px;
		background: var(--primary);
	}
</style>
