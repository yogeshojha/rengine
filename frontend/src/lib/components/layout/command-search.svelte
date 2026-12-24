<script lang="ts">
	import FolderOpen from '@lucide/svelte/icons/folder-open';
	import { dashboardStore } from '$lib/stores/dashboard.svelte';
	import { isScoped } from '$lib/utilities/surface-scope';
	import CommandRow from './palette/command-row.svelte';
	import Keyboard from '@lucide/svelte/icons/keyboard';
	import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Shortcuts from './palette/shortcuts.svelte';
	import { parseInput } from './palette/modes';
	import { recentProjectIds } from './project-groups';
	import { usePageCommands } from './palette/context.svelte';
	import { savedCommands } from './palette/views';
	import {
		homeGroups,
		personalizable,
		preferenceKey,
		preferences,
		rankCommands,
		remember,
		savePreferences,
		togglePin
	} from './palette/personal';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import * as Command from '$lib/components/ui/command/index.js';
	import { Kbd } from '$lib/components/ui/kbd/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import Crosshair from '@lucide/svelte/icons/crosshair';
	import Play from '@lucide/svelte/icons/play';
	import Radar from '@lucide/svelte/icons/radar';
	import SearchIcon from '@lucide/svelte/icons/search';
	import ShieldAlert from '@lucide/svelte/icons/shield-alert';
	import Sparkles from '@lucide/svelte/icons/sparkles';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { tick, untrack } from 'svelte';
	import { setMode, resetMode } from 'mode-watcher';
	import { toast } from 'svelte-sonner';

	import { ROUTES, UUID_REGEX, projectSwitchRedirect } from '$lib/config/routes';
	import { SURFACE } from '$lib/config/surface';
	import { TOOLBOX_ICON } from '$lib/config/toolbox';
	import {
		buildCommands,
		GROUP_LABELS,
		type PaletteCommand,
		PALETTE_GROUPS
	} from '$lib/config/command-palette';
	import {
		assetLookups,
		COMMAND_PREFIX,
		cveId,
		cveLookups,
		hashLookups,
		isCve,
		isHexHash,
		isQuestion,
		queryDimensions,
		searchHref,
		type AssetLookup,
		type PaletteScope
	} from '$lib/utilities/palette';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import { plural } from '$lib/utilities/strings';
	import { SEARCH_DEBOUNCE_MS, CANCEL_SCAN_BODY } from '$lib/utilities/scan-status';
	import { estateApi } from '$lib/api/ask';
	import { Feature } from '$lib/config/features';
	import { may } from '$lib/utilities/features';
	import { targetsApi } from '$lib/api/targets';
	import { scansApi } from '$lib/api/scans';
	import { auth } from '$lib/stores/auth.svelte';
	import { breadcrumbStore } from '$lib/stores/breadcrumbs.svelte';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { QUERY_SCHEMAS, loadAllSchemas } from '$lib/stores/query-schema.svelte';
	import { recent } from '$lib/stores/recent.svelte';
	import type { Project } from '$lib/types/project';
	import type { ScanRead } from '$lib/types/scan';
	import { TargetType, type Target as TargetEntity } from '$lib/types/target';
	import { IS_MAC } from '$lib/utils';

	let {
		onAddTarget,
		onScan,
		onToolbox
	}: {
		onAddTarget: () => void;
		onScan: (value?: string) => void;
		onToolbox: (value: string) => void;
	} = $props();

	const MAX_COMMANDS = 6;
	const MAX_QUERY_DIMENSIONS = 3;
	const MAX_RECENTS = 3;

	let commandOpen = $state(false);
	let askReady = $state(false);
	let raw = $state('');
	let searchResults = $state<TargetEntity[]>([]);
	let searching = $state(false);
	let validType = $state<TargetType | null>(null);
	let validValue = $state<string | null>(null);
	let cancelTarget = $state<ScanRead | null>(null);
	let cancelAllOpen = $state(false);
	let cancelling = $state(false);

	const searchShortcut = IS_MAC ? '⌘K' : 'Ctrl+K';

	const activeProject = $derived(projectsStore.activeProject);
	const projectId = $derived(activeProject?.id ?? '');
	const scopedCount = $derived(
		page.url.pathname === ROUTES.dashboard && isScoped(dashboardStore.scope)
			? dashboardStore.overview?.targets_total
			: undefined
	);

	const userId = $derived(auth.user?.id ?? '');
	const key = $derived(preferenceKey(userId, projectId));
	const pageCommands = usePageCommands();
	let prefs = $state(preferences(null));
	let selected = $state('');
	let input = $state<HTMLInputElement | null>(null);
	let resetOpen = $state(false);
	const { mode, term } = $derived(parseInput(raw));
	const commandMode = $derived(!!mode);
	const help = $derived(mode?.prefix === '?');

	$effect(() => {
		prefs = preferences(key);
		commandOpen = false;
		resetOpen = false;
	});

	async function showMode(prefix: string) {
		raw = prefix;
		await tick();
		input?.focus();
		input?.setSelectionRange(raw.length, raw.length);
	}

	function pin(command: PaletteCommand) {
		const next = togglePin(prefs, command.id);
		if (!next) {
			toast.info('Three pins per project. Unpin one or use Reset suggestions.');
			return;
		}
		prefs = next;
		if (!savePreferences(key, next)) toast.warning('Pins are available for this session only');
		input?.focus();
	}

	function choose(command: PaletteCommand) {
		if (command.id === 'palette:help') return command.run();
		const next = remember(prefs, command);
		if (next !== prefs) {
			prefs = next;
			savePreferences(key, next);
		}
		run(command.run);
	}

	function resetPreferences() {
		prefs = { pins: [], history: [] };
		if (!savePreferences(key, prefs)) toast.warning('Could not clear browser preferences');
		resetOpen = false;
	}

	const scope = $derived.by<PaletteScope>(() => {
		const path = page.url.pathname;
		const id = page.params.id;
		if (id && UUID_REGEX.test(id)) {
			const label =
				breadcrumbStore.getLabel(id) ??
				(breadcrumbStore.getTrail(id) ?? []).map((crumb) => crumb.label).join(' · ');
			if (path === ROUTES.scan(id)) {
				return {
					kind: 'scan',
					label: label || 'This run',
					scanId: id,
					targetId: null,
					targetValue: null
				};
			}
			if (path === ROUTES.target(id)) {
				return {
					kind: 'target',
					label: label || 'This target',
					scanId: null,
					targetId: id,
					targetValue: label || null
				};
			}
		}
		return {
			kind: 'project',
			label: activeProject?.name ?? '',
			scanId: null,
			targetId: null,
			targetValue: null
		};
	});

	$effect(() => {
		if (!commandOpen) return;
		untrack(() => void loadAllSchemas());
		askReady = false;
		if (!may(Feature.AI)) return;
		let stale = false;
		void estateApi
			.status()
			.then((status) => {
				if (!stale) askReady = status.available;
			})
			.catch(() => {
				/* Ask is optional. */
			});
		return () => {
			stale = true;
		};
	});

	$effect(() => {
		const value = commandMode || !commandOpen ? '' : term;
		searchResults = [];
		validType = null;
		validValue = null;
		if (value.length < 2) {
			searching = false;
			return;
		}
		searching = true;
		const slug = projectsStore.activeProject?.slug;
		let stale = false;
		const t = setTimeout(async () => {
			try {
				const [results, check] = await Promise.all([
					targetsApi.searchByValue(value, slug),
					/\s/.test(value) || !may(Feature.TARGETS)
						? Promise.resolve(null)
						: targetsApi.validate({ target_value: value }).catch(() => null)
				]);
				if (stale) return;
				searchResults = results;
				validType = check?.valid ? check.target_type : null;
				validValue = check?.valid ? check.target_value || value : null;
			} catch {
				if (stale) return;
				searchResults = [];
				validType = null;
				validValue = null;
			} finally {
				if (!stale) searching = false;
			}
		}, SEARCH_DEBOUNCE_MS);
		return () => {
			stale = true;
			clearTimeout(t);
		};
	});

	$effect(() => {
		if (!commandOpen) {
			raw = '';
			selected = '';
		}
	});

	$effect(() => {
		const handleKeydown = (e: KeyboardEvent) => {
			if (e.shiftKey || e.isComposing) return;
			if (commandOpen && e.altKey && e.code === 'KeyP') {
				e.preventDefault();
				if (!e.repeat && pinnable) pin(pinnable);
				return;
			}
			if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
				e.preventDefault();
				commandOpen = !commandOpen;
			}
		};
		document.addEventListener('keydown', handleKeydown);
		return () => document.removeEventListener('keydown', handleKeydown);
	});

	function close() {
		commandOpen = false;
	}

	function run(action: () => void) {
		close();
		action();
	}

	function switchProject(project: Project) {
		const redirect = projectSwitchRedirect(page.url.pathname, project.slug);
		if (redirect) void goto(redirect);
		else projectsStore.setActiveProject(project);
	}

	async function copyLink() {
		const ok = await writeClipboard(window.location.href);
		if (ok) toast.success('Link copied');
		else toast.error('Link not copied');
	}

	async function pause(scan: ScanRead) {
		if (await liveScans.pause(scan)) toast.success('Scan paused');
		else toast.error(liveScans.error ?? 'Scan not paused');
	}

	async function resume(scan: ScanRead) {
		if (await liveScans.resume(scan)) toast.success('Scan resumed');
		else toast.error(liveScans.error ?? 'Scan not resumed');
	}

	async function confirmCancel() {
		const scan = cancelTarget;
		if (!scan) return;
		cancelling = true;
		const ok = await liveScans.cancel(scan);
		cancelling = false;
		if (ok) {
			cancelTarget = null;
			toast.success('Scan cancelled');
		} else toast.error('Scan not cancelled');
	}

	async function confirmCancelAll() {
		if (!projectId) return;
		cancelling = true;
		try {
			const { cancelled } = await scansApi.cancelAll(projectId);
			liveScans.refresh();
			cancelAllOpen = false;
			toast.success(`${plural(cancelled, 'scan')} cancelled`);
		} catch {
			toast.error('Scans not cancelled');
		} finally {
			cancelling = false;
		}
	}

	const base = $derived(
		buildCommands({
			scope,
			liveScans: liveScans.open,
			projects: projectsStore.projects,
			activeProjectId: projectId,
			pathname: page.url.pathname,
			recentProjects: commandOpen ? recentProjectIds(userId) : [],
			has: (capability) => capabilitiesStore.has(capability),
			may,
			isAdmin: auth.user?.is_superuser ?? false,
			actions: {
				go: (href) => void goto(href),
				addTarget: onAddTarget,
				startScan: (value) => onScan(value),
				pause: (scan) => void pause(scan),
				resume: (scan) => void resume(scan),
				cancel: (scan) => (cancelTarget = scan),
				cancelAll: () => (cancelAllOpen = true),
				copyLink: () => void copyLink(),
				switchProject: (project) => switchProject(project),
				setTheme: (mode) => (mode === 'system' ? resetMode() : setMode(mode))
			}
		})
	);

	const views = $derived(commandOpen ? savedCommands(userId, projectId) : []);
	const commands = $derived.by<PaletteCommand[]>(() => {
		if (!commandOpen) return [];
		const extras: PaletteCommand[] = [
			{
				id: 'palette:help',
				label: 'Keyboard shortcuts',
				keywords: 'help hotkeys commands',
				icon: Keyboard,
				group: 'instance',
				hint: '?',
				run: () => showMode('?')
			}
		];
		if (prefs.pins.length || prefs.history.length)
			extras.push({
				id: 'palette:reset',
				label: 'Reset suggestions',
				keywords: 'clear pins preferences history',
				icon: RotateCcw,
				group: 'instance',
				run: () => (resetOpen = true)
			});
		return [...pageCommands(), ...views, ...base, ...extras];
	});
	const pinnable = $derived(
		key ? commands.find((c) => c.id === selected && personalizable(c)) : undefined
	);
	const matched = $derived(
		rankCommands(
			commands.filter((c) => !mode?.group || mode.group === c.group),
			term,
			prefs
		)
	);

	const grouped = $derived(
		PALETTE_GROUPS.map((group) => ({
			group,
			items: matched.filter((c) => c.group === group)
		})).filter((entry) => entry.items.length > 0)
	);

	const queryMatches = $derived.by(() => {
		if (commandMode || !term) return [];
		return queryDimensions(term, (dimension) => {
			const store = QUERY_SCHEMAS[dimension];
			return (name: string) => store.byName.has(name);
		}).slice(0, MAX_QUERY_DIMENSIONS);
	});

	const lookups = $derived.by<AssetLookup[]>(() => {
		if (commandMode || !term) return [];
		if (isCve(term)) return cveLookups(term);
		if (isHexHash(term)) return hashLookups(term);
		return assetLookups(validValue ?? term, validType);
	});

	const visits = $derived(
		commandOpen
			? recent
					.opened(userId, projectId)
					.filter((v) => v.id !== scope.targetId && v.id !== scope.scanId)
					.slice(0, MAX_RECENTS)
			: []
	);
	const searches = $derived(
		commandOpen ? recent.searches(userId, projectId).slice(0, MAX_RECENTS) : []
	);
	const runnable = $derived(!!validValue && (may(Feature.SCANS) || may(Feature.TOOLBOX)));
	const showRecents = $derived(!commandMode && !term);
	const home = $derived(homeGroups(commands, prefs));
</script>

{#snippet commandRow(command: PaletteCommand)}
	<CommandRow
		{command}
		pinned={prefs.pins.includes(command.id)}
		onChoose={choose}
		onPin={key && personalizable(command) ? pin : undefined}
	/>
{/snippet}

<Button
	variant="ghost"
	size="icon"
	class="@xl/topbar:hidden"
	aria-label="Search"
	onclick={() => (commandOpen = true)}
>
	<SearchIcon class="h-4 w-4" />
</Button>
<Button
	variant="outline"
	class="relative hidden h-9 justify-start rounded-md text-sm text-muted-foreground @xl/topbar:inline-flex @xl/topbar:w-64 @4xl/topbar:w-80"
	onclick={() => (commandOpen = true)}
>
	<SearchIcon class="h-4 w-4" />
	<span>Search…</span>
	<Kbd class="absolute top-1/2 right-1.5 hidden -translate-y-1/2 sm:inline-flex"
		>{searchShortcut}</Kbd
	>
</Button>

<Command.Dialog
	bind:open={commandOpen}
	bind:value={selected}
	title="Search"
	description="Assets, searches and commands"
	shouldFilter={false}
	class="sm:max-w-xl [&_[data-command-item]]:cursor-pointer [&_[data-command-item]]:py-2!"
>
	<Command.Input
		bind:ref={input}
		bind:value={raw}
		placeholder="Search assets, queries or commands…"
	/>
	{#if activeProject}
		<div
			class="flex items-center gap-2 border-b bg-muted/30 px-4 py-2 text-xs text-muted-foreground"
		>
			<FolderOpen class="size-3.5 shrink-0" />
			<span class="truncate font-medium text-foreground">{activeProject.name}</span>
			{#if scopedCount !== undefined}
				<span class="shrink-0">{plural(scopedCount, 'target')} in scope</span>
			{:else if scope.kind === 'project'}<span class="shrink-0"
					>{plural(activeProject.target_count, 'target')}</span
				>
			{:else}<span class="truncate">/ {scope.label}</span>{/if}
			{#if mode && !mode.group && !term}<span class="ms-auto truncate text-foreground"
					>{mode.label}</span
				>{/if}
		</div>
	{/if}
	<Command.List class="max-h-[min(28rem,60dvh)]">
		{#if searching && !commandMode && term.length >= 2 && !searchResults.length && !validValue}
			<div class="flex flex-col gap-2 p-2" aria-busy="true">
				{#each Array(3) as _, i (i)}
					<div class="flex items-center gap-2 px-2 py-1.5">
						<Skeleton class="size-4 shrink-0 rounded" />
						<Skeleton class="h-3.5 {i % 2 ? 'w-40' : 'w-56'} max-w-full" />
					</div>
				{/each}
			</div>
		{/if}

		{#if showRecents}
			{#if home.pins.length}
				<Command.Group heading="Pinned">
					{#each home.pins as command (command.id)}{@render commandRow(command)}{/each}
				</Command.Group>
			{/if}
			{#if home.suggested.length}
				<Command.Group heading="Suggested">
					{#each home.suggested as command (command.id)}{@render commandRow(command)}{/each}
				</Command.Group>
			{/if}
			{#if visits.length}
				<Command.Group heading="Recent">
					{#each visits as visit (visit.kind + visit.id)}
						<Command.Item
							value="visit:{visit.id}"
							onSelect={() =>
								run(() =>
									goto(visit.kind === 'scan' ? ROUTES.scan(visit.id) : ROUTES.target(visit.id))
								)}
						>
							{#if visit.kind === 'scan'}
								<Radar class="h-4 w-4 shrink-0" />
							{:else}
								<Crosshair class="h-4 w-4 shrink-0" />
							{/if}
							<span class="truncate">{visit.label}</span>
						</Command.Item>
					{/each}
				</Command.Group>
			{/if}
			{#if searches.length}
				<Command.Group heading="Recent searches">
					{#each searches as entry (entry.dimension + entry.query)}
						{@const spec = SURFACE[entry.dimension]}
						<Command.Item
							value="search:{entry.dimension}:{entry.query}"
							onSelect={() =>
								run(() => goto(searchHref(entry.dimension, entry.query, scope, 'project')))}
						>
							<spec.icon class="h-4 w-4 shrink-0" />
							<span class="truncate font-mono text-xs">{entry.query}</span>
							<Command.Shortcut>{spec.label}</Command.Shortcut>
						</Command.Item>
					{/each}
				</Command.Group>
			{/if}
			{#if home.quick.length}
				<Command.Group heading="Quick actions">
					{#each home.quick as command (command.id)}
						{@render commandRow(command)}
					{/each}
				</Command.Group>
			{/if}
		{/if}

		{#if !commandMode && term}
			{#if searchResults.length}
				<Command.Group heading="Targets">
					{#each searchResults as t (t.id)}
						<Command.Item
							value="target:{t.id}"
							onSelect={() => run(() => goto(ROUTES.target(t.id)))}
						>
							<Crosshair class="h-4 w-4 shrink-0" />
							<span class="truncate">{t.target_value}</span>
							<Command.Shortcut>{t.target_type}</Command.Shortcut>
						</Command.Item>
					{/each}
				</Command.Group>
			{/if}

			{#if isCve(term) || lookups.length}
				<Command.Group heading="Find">
					{#if isCve(term)}
						<Command.Item
							value="cve:page"
							onSelect={() => run(() => goto(ROUTES.cve(cveId(term))))}
						>
							<ShieldAlert class="h-4 w-4 shrink-0" />
							<span class="truncate">{cveId(term)}</span>
							<Command.Shortcut>Exposure</Command.Shortcut>
						</Command.Item>
					{/if}
					{#each lookups as lookup (lookup.dimension + lookup.query)}
						{@const spec = SURFACE[lookup.dimension]}
						<Command.Item
							value="find:{lookup.dimension}:{lookup.query}"
							onSelect={() =>
								run(() => goto(searchHref(lookup.dimension, lookup.query, scope, 'project')))}
						>
							<spec.icon class="h-4 w-4 shrink-0" />
							<span class="truncate">{spec.label}</span>
							<Command.Shortcut class="truncate font-mono">{lookup.query}</Command.Shortcut>
						</Command.Item>
					{/each}
				</Command.Group>
			{/if}

			{#if queryMatches.length}
				<Command.Group heading="Search">
					{#each queryMatches as match (match.dimension)}
						{@const spec = SURFACE[match.dimension]}
						{#if scope.kind !== 'project'}
							<Command.Item
								value="query:here:{match.dimension}"
								onSelect={() => run(() => goto(searchHref(match.dimension, term, scope, 'here')))}
							>
								<spec.icon class="h-4 w-4 shrink-0" />
								<span class="truncate">{spec.label}</span>
								<Command.Shortcut class="truncate">{scope.label}</Command.Shortcut>
							</Command.Item>
						{/if}
						<Command.Item
							value="query:project:{match.dimension}"
							onSelect={() => run(() => goto(searchHref(match.dimension, term, scope, 'project')))}
						>
							<spec.icon class="h-4 w-4 shrink-0" />
							<span class="truncate">{spec.label}</span>
							<Command.Shortcut class="truncate">{activeProject?.name ?? ''}</Command.Shortcut>
						</Command.Item>
					{/each}
				</Command.Group>
			{/if}

			{#if askReady && isQuestion(term)}
				<Command.Group heading="Ask">
					<Command.Item
						value="ask:{term}"
						onSelect={() => run(() => goto(ROUTES.ask({ q: term })))}
					>
						<Sparkles class="h-4 w-4 shrink-0 text-primary" />
						<span class="truncate">{term}</span>
						<Command.Shortcut>Ask</Command.Shortcut>
					</Command.Item>
				</Command.Group>
			{/if}

			{#if runnable}
				<Command.Group heading="Run">
					{#if may(Feature.SCANS)}
						<Command.Item
							value="scan:{validValue}"
							onSelect={() => run(() => onScan(validValue ?? undefined))}
						>
							<Play class="h-4 w-4 shrink-0" />
							<span class="truncate">Start scan</span>
							<Command.Shortcut class="truncate font-mono">{validValue}</Command.Shortcut>
						</Command.Item>
					{/if}
					{#if may(Feature.TOOLBOX)}
						<Command.Item
							value="toolbox:{validValue}"
							onSelect={() => run(() => onToolbox(validValue ?? ''))}
						>
							<TOOLBOX_ICON class="h-4 w-4 shrink-0" />
							<span class="truncate">Open in Toolbox</span>
							<Command.Shortcut class="truncate font-mono">{validValue}</Command.Shortcut>
						</Command.Item>
					{/if}
				</Command.Group>
			{/if}

			{#if matched.length}
				<Command.Group heading="Commands">
					{#each matched.slice(0, MAX_COMMANDS) as command (command.id)}
						{@render commandRow(command)}
					{/each}
					{#if matched.length > MAX_COMMANDS}
						<Command.Item value="mode:all" onSelect={() => showMode(COMMAND_PREFIX + ' ' + term)}>
							<ArrowRight class="size-4!" />Show all {matched.length} commands
						</Command.Item>
					{/if}
				</Command.Group>
			{/if}

			{#if !searching && !searchResults.length && !lookups.length && !queryMatches.length && !matched.length && !runnable && !(askReady && isQuestion(term))}
				<div class="py-6 text-center text-sm text-muted-foreground">Nothing matches</div>
			{/if}
		{/if}

		{#if help}
			<Shortcuts select={showMode} {term} />
		{:else if commandMode}
			{#if term && matched.length}
				<Command.Group heading={mode?.label}>
					{#each matched as command (command.id)}{@render commandRow(command)}{/each}
				</Command.Group>
			{:else}
				{#each grouped as entry (entry.group)}
					<Command.Group heading={GROUP_LABELS[entry.group]}>
						{#each entry.items as command (command.id)}
							{@render commandRow(command)}
						{/each}
					</Command.Group>
				{/each}
			{/if}
			{#if !grouped.length}
				<div class="py-6 text-center text-sm text-muted-foreground">
					{mode?.prefix === '#' && !views.length
						? 'Save a view on the dashboard to find it here.'
						: mode?.prefix === '@' && !term
							? 'No other projects'
							: 'No matches found'}
				</div>
			{/if}
		{/if}
	</Command.List>

	<div
		class="flex items-center gap-1 border-t px-2 py-1.5 text-muted-foreground"
		data-palette-legend
	>
		<Button
			variant="ghost"
			size="sm"
			class="h-7 gap-1.5 px-2 text-xs"
			onclick={() => showMode(commandMode ? '' : COMMAND_PREFIX)}
		>
			<Kbd>{commandMode ? '⌫' : COMMAND_PREFIX}</Kbd>{commandMode ? 'Search' : 'Commands'}
		</Button>
		<Button
			variant="ghost"
			size="sm"
			class="h-7 gap-1.5 px-2 text-xs"
			onclick={() => showMode(help ? '' : '?')}
		>
			<Kbd>?</Kbd>Shortcuts
		</Button>
		<div class="ms-auto flex items-center gap-3 pe-1 text-xs">
			{#if pinnable}
				<span class="hidden items-center gap-1.5 sm:inline-flex"
					><Kbd>{IS_MAC ? '⌥P' : 'Alt+P'}</Kbd>{prefs.pins.includes(pinnable.id)
						? 'Unpin'
						: 'Pin'}</span
				>
			{/if}
			{#if selected}<span class="hidden items-center gap-1.5 sm:inline-flex"><Kbd>↵</Kbd>Open</span
				>{/if}
		</div>
	</div>
</Command.Dialog>

<ConfirmDialog
	open={resetOpen}
	title="Reset suggestions?"
	description="Remove pins and learned command preferences for {activeProject?.name} in this browser. Saved views and recent searches will stay."
	confirmLabel="Reset suggestions"
	onConfirm={resetPreferences}
	onOpenChange={(o) => (resetOpen = o)}
/>

<ConfirmDialog
	open={!!cancelTarget}
	title="Cancel scan"
	description={CANCEL_SCAN_BODY}
	confirmLabel="Cancel scan"
	cancelLabel="Keep running"
	destructive
	loading={cancelling}
	loadingLabel="Cancelling"
	onOpenChange={(o) => !o && (cancelTarget = null)}
	onConfirm={confirmCancel}
/>

<ConfirmDialog
	open={cancelAllOpen}
	title="Cancel all unfinished scans"
	description="Running, queued and paused scans stop and are marked cancelled."
	confirmLabel="Cancel scans"
	cancelLabel="Keep running"
	destructive
	loading={cancelling}
	loadingLabel="Cancelling"
	onOpenChange={(o) => (cancelAllOpen = o)}
	onConfirm={confirmCancelAll}
/>
