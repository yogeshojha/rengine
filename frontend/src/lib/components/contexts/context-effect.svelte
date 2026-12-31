<script lang="ts">
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { untrack } from 'svelte';
	import * as Select from '$lib/components/ui/select';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import { Spinner } from '$lib/components/ui/spinner';
	import { Button } from '$lib/components/ui/button';
	import EmptyState from '$lib/components/empty-state.svelte';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { goto } from '$app/navigation';
	import { ROUTES } from '$lib/config/routes';
	import { scanEnginesApi } from '$lib/api/scan-engines';
	import { scanEnginesStore } from '$lib/stores/scan-engines.svelte';
	import { engineCatalogStore } from '$lib/stores/engine-catalog.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import {
		defaultEngine,
		targetTypeLabel,
		targetTypePhrase,
		type EnginePreviewResult,
		type ScanEngine
	} from '$lib/types/scan-engine';
	import { TargetType } from '$lib/types/target';
	import { MASK } from '$lib/constants';
	import type { AuthConfig, HttpProtocol, ScanContextCreate } from '$lib/types/scan-context';
	import type { PreviewTool } from '$lib/types/scan';
	import { secretFieldFor, validScope } from './context-form';
	import { HTTP_PROTOCOL_LABELS } from './context-summary';

	interface Props {
		draft: ScanContextCreate | null;
	}

	let { draft }: Props = $props();

	const DEBOUNCE_MS = 300;

	let engineId = $state('');
	let targetType = $state<string>(TargetType.DOMAIN);
	const article = $derived(targetTypePhrase(targetType).split(' ', 1)[0]);
	let plain = $state<EnginePreviewResult | null>(null);
	let merged = $state<EnginePreviewResult | null>(null);
	let isLoading = $state(false);
	let error = $state<string | null>(null);

	const engines = $derived(scanEnginesStore.engines);
	const engine = $derived(engines.find((e) => e.id === engineId));

	$effect(() => {
		untrack(() => engineCatalogStore.fetch());
		const project = projectsStore.activeProject;
		if (!project) return;
		untrack(() => {
			if (scanEnginesStore.fetchedProjectId !== project.id && !scanEnginesStore.isLoading) {
				scanEnginesStore.fetchEngines(project.id);
			}
		});
	});

	$effect(() => {
		const first = defaultEngine(engines);
		if (!engineId && first) untrack(() => (engineId = first.id));
	});

	function retryEngines() {
		const project = projectsStore.activeProject;
		if (project) scanEnginesStore.fetchEngines(project.id);
	}

	function previewContext(d: ScanContextCreate): ScanContextCreate {
		const auth = { ...d.auth } as AuthConfig;
		const secret = secretFieldFor(d.auth_type);
		if (secret && !auth[secret]) auth[secret] = MASK;
		return {
			...validScope(d),
			name: d.name.trim() || 'Untitled context',
			auth,
			extra_headers: d.extra_headers.filter((h) => h.name.trim())
		};
	}

	$effect(() => {
		const selected = engine;
		const target = targetType;
		const snapshot = draft ? JSON.stringify(draft) : null;
		if (!selected || !snapshot) return;
		const timer = setTimeout(() => refresh(selected, target, JSON.parse(snapshot)), DEBOUNCE_MS);
		return () => clearTimeout(timer);
	});

	let token = 0;
	async function refresh(selected: ScanEngine, target_type: string, d: ScanContextCreate) {
		const mine = ++token;
		isLoading = true;
		error = null;
		try {
			const body = {
				target_type,
				intensity: selected.intensity,
				stages: selected.stages ?? {}
			};
			const [base, withContext] = await Promise.all([
				scanEnginesApi.preview(body),
				scanEnginesApi.preview({ ...body, context: previewContext(d) })
			]);
			if (mine !== token) return;
			plain = base;
			merged = withContext;
		} catch (e) {
			if (mine === token) error = e instanceof Error ? e.message : 'Preview unavailable';
		} finally {
			if (mine === token) isLoading = false;
		}
	}

	interface Change {
		group: string;
		label: string;
		from: string | null;
		to: string;
	}

	function fieldTitle(stage: string, field: string): string {
		return engineCatalogStore.stage(stage)?.fields.find((f) => f.name === field)?.title ?? field;
	}

	function protocolLabel(value: string): string {
		return HTTP_PROTOCOL_LABELS[value as HttpProtocol] ?? value;
	}

	const TRANSPORT: { key: 'rate' | 'threads' | 'timeout'; label: string; unit: string }[] = [
		{ key: 'rate', label: 'Rate', unit: '/s' },
		{ key: 'threads', label: 'Threads', unit: '' },
		{ key: 'timeout', label: 'Timeout', unit: 's' }
	];

	function transportChanges(tool: PreviewTool, base: PreviewTool | undefined): Change[] {
		return TRANSPORT.filter(({ key }) => tool[key] && tool[key] !== base?.[key]).map(
			({ key, label, unit }) => ({
				group: 'Throughput',
				label: `${tool.label} · ${label}`,
				from: base?.[key] ? `${base[key]}${unit}` : null,
				to: `${tool[key]}${unit}`
			})
		);
	}

	function list(items: string[], max = 3): string {
		const shown = items.slice(0, max).join(', ');
		return items.length > max ? `${shown} +${items.length - max}` : shown;
	}

	const changes = $derived.by<Change[]>(() => {
		if (!plain || !merged) return [];
		const out: Change[] = [];
		const before = plain.resolved;
		const after = merged.resolved;

		const newHeaders = after.header_names.filter((h) => !before.header_names.includes(h));
		if (newHeaders.length) {
			out.push({ group: 'Requests', label: 'Headers injected', from: null, to: list(newHeaders) });
		}
		if (after.http_protocol !== before.http_protocol) {
			out.push({
				group: 'Requests',
				label: 'Protocol',
				from: protocolLabel(before.http_protocol),
				to: protocolLabel(after.http_protocol)
			});
		}
		if (after.follow_redirects !== before.follow_redirects) {
			out.push({
				group: 'Requests',
				label: 'Follow redirects',
				from: before.follow_redirects == null ? 'engine default' : String(before.follow_redirects),
				to: after.follow_redirects ? 'follow' : 'do not follow'
			});
		}

		const baseTools = new Map(plain.phases.flatMap((p) => p.tools).map((t) => [t.capability, t]));
		for (const tool of merged.phases.flatMap((p) => p.tools)) {
			out.push(...transportChanges(tool, baseTools.get(tool.capability)));
		}

		for (const [stage, config] of Object.entries(merged.resolved_stages)) {
			const base = plain.resolved_stages[stage] ?? {};
			const title = engineCatalogStore.stage(stage)?.title ?? stage;
			for (const [field, value] of Object.entries(config)) {
				if (JSON.stringify(base[field]) === JSON.stringify(value)) continue;
				out.push({
					group: 'Throughput',
					label: `${title} · ${fieldTitle(stage, field)}`,
					from: String(base[field]),
					to: String(value)
				});
			}
		}

		if (after.included_subdomains.length) {
			out.push({
				group: 'Scope',
				label: 'Included subdomains',
				from: null,
				to: list(after.included_subdomains)
			});
		}
		if (after.excluded_subdomains.length) {
			out.push({
				group: 'Scope',
				label: 'Excluded subdomain patterns',
				from: null,
				to: list(after.excluded_subdomains)
			});
		}
		if (after.excluded_paths.length) {
			out.push({
				group: 'Scope',
				label: 'Excluded paths',
				from: null,
				to: list(after.excluded_paths)
			});
		}
		if (after.excluded_ips.length) {
			out.push({ group: 'Scope', label: 'Excluded IPs', from: null, to: list(after.excluded_ips) });
		}
		return out;
	});

	const groups = $derived.by(() => {
		const map: Record<string, Change[]> = {};
		for (const change of changes) (map[change.group] ??= []).push(change);
		return Object.entries(map);
	});
</script>

<div class="wrap">
	<div class="head">
		<span class="dim">Applied to</span>
		<Select.Root type="single" value={engineId} onValueChange={(v) => v && (engineId = v)}>
			<Select.Trigger
				class="h-6 w-auto max-w-[180px] gap-1 border-0 bg-muted px-2 text-xs font-medium shadow-none"
				aria-label="Engine to preview against"
			>
				<span class="truncate">{engine?.name ?? 'Select an engine'}</span>
			</Select.Trigger>
			<Select.Content>
				{#each engines as e (e.id)}
					<Select.Item value={e.id} label={e.name}>{e.name}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
		<span class="dim">against {article}</span>
		<Select.Root type="single" value={targetType} onValueChange={(v) => v && (targetType = v)}>
			<Select.Trigger
				class="h-6 w-auto min-w-[88px] gap-1 border-0 bg-muted px-2 text-xs font-medium shadow-none"
				aria-label="Target type"
			>
				{targetTypeLabel(targetType)}
			</Select.Trigger>
			<Select.Content>
				{#each engineCatalogStore.targetTypes as t (t)}
					<Select.Item value={t} label={targetTypeLabel(t)}>{targetTypeLabel(t)}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
		<span class="dim">target</span>
		{#if isLoading}<Spinner size={11} class="text-muted-foreground" />{/if}
	</div>

	<ScrollArea class="min-h-0 flex-1">
		<div class="body">
			{#if error}
				<p class="err">{error}</p>
			{:else if !engines.length && scanEnginesStore.error && !scanEnginesStore.isLoading}
				<EmptyState title="Scan engines not loaded" description={scanEnginesStore.error} compact>
					<Button variant="outline" size="sm" onclick={retryEngines}>Retry</Button>
				</EmptyState>
			{:else if !engines.length && scanEnginesStore.hasFetched}
				<EmptyState title="No scan engines" compact>
					<Button variant="outline" size="sm" onclick={() => goto(ROUTES.engines)}>
						Scan engines <ArrowRight size={13} />
					</Button>
				</EmptyState>
			{:else if !plain || !merged}
				<div class="flex flex-col gap-2">
					{#each Array(6) as _, i (i)}
						<Skeleton class="h-3.5 {i % 2 ? 'w-2/3' : 'w-full'}" />
					{/each}
				</div>
			{:else if !changes.length}
				<p class="count">No overrides</p>
			{:else}
				<p class="count">
					<strong>{changes.length}</strong>
					change{changes.length === 1 ? '' : 's'} to {engine?.name}
				</p>
				{#each groups as [group, items] (group)}
					<p class="group">{group}</p>
					{#each items as change (change.label + change.to)}
						<div class="row">
							<span class="label">{change.label}</span>
							<span class="delta">
								{#if change.from !== null}
									<span class="from">{change.from}</span>
									<ArrowRight size={11} class="arrow" />
								{/if}
								<span class="to">{change.to}</span>
							</span>
						</div>
					{/each}
				{/each}
			{/if}
		</div>
	</ScrollArea>
</div>

<style>
	.wrap {
		display: flex;
		flex-direction: column;
		min-height: 0;
		height: 100%;
	}
	.head {
		display: flex;
		align-items: center;
		gap: calc(var(--spacing) * 1.5);
		flex-wrap: wrap;
		flex-shrink: 0;
		padding: calc(var(--spacing) * 1.5) calc(var(--spacing) * 3.5);
		border-bottom: 1px solid var(--border);
		font-size: var(--text-xs);
	}
	.dim {
		color: var(--muted-foreground);
	}
	.body {
		padding: calc(var(--spacing) * 3) calc(var(--spacing) * 3.5) calc(var(--spacing) * 5);
	}
	.err {
		font-size: var(--text-xs);
		line-height: 1.55;
		color: var(--destructive);
	}
	.count {
		font-size: var(--text-xs);
		color: var(--muted-foreground);
		margin-bottom: calc(var(--spacing) * 1.5);
	}
	.count strong {
		color: var(--foreground);
		font-weight: 600;
	}
	.group {
		font-size: var(--text-2xs);
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.025em;
		color: var(--muted-foreground);
		margin: calc(var(--spacing) * 3.5) 0 calc(var(--spacing) * 1);
	}
	.row {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: calc(var(--spacing) * 3);
		padding: calc(var(--spacing) * 1) 0;
		border-bottom: 1px solid color-mix(in oklch, var(--border) 60%, transparent);
		font-size: var(--text-xs);
	}
	.row:last-child {
		border-bottom: none;
	}
	.label {
		color: var(--muted-foreground);
		min-width: 0;
	}
	.delta {
		display: inline-flex;
		align-items: center;
		gap: calc(var(--spacing) * 1);
		flex-shrink: 0;
		max-width: 60%;
		font-family: var(--font-mono, ui-monospace, monospace);
		font-size: var(--text-xs);
		font-variant-numeric: tabular-nums;
	}
	.from {
		color: var(--muted-foreground);
		text-decoration: line-through;
		opacity: 0.7;
	}
	.delta :global(.arrow) {
		color: var(--muted-foreground);
		flex-shrink: 0;
	}
	.to {
		color: var(--foreground);
		font-weight: 500;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
</style>
