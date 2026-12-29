<script lang="ts">
	import { onMount } from 'svelte';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Check from '@lucide/svelte/icons/check';
	import Layers from '@lucide/svelte/icons/layers';
	import Plus from '@lucide/svelte/icons/plus';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Sunrise from '@lucide/svelte/icons/sunrise';
	import Target from '@lucide/svelte/icons/target';
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import { Button } from '$lib/components/ui/button';
	import { Feature } from '$lib/config/features';
	import { ROUTES } from '$lib/config/routes';
	import { InstanceMode } from '$lib/config/capabilities';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { liveScans } from '$lib/stores/live-scans.svelte';
	import { dashboardStore as store } from '$lib/stores/dashboard.svelte';
	import type { DashboardOverview } from '$lib/types/dashboard';
	import type { ScanRead } from '$lib/types/scan';
	import { plural } from '$lib/utilities/strings';
	import { may } from '$lib/utilities/features';
	import { useScopedRoutes } from '../scope-links';
	import World from '../overview/world.svelte';
	import ReadinessStrip from './readiness-strip.svelte';
	import SampleDashboard from './sample-dashboard.svelte';
	import { baselineSummary, type SetupStage } from './setup';
	import './setup.css';

	let {
		overview,
		stage,
		live,
		projectName,
		onAdd,
		onDashboard
	}: {
		overview: DashboardOverview;
		stage: SetupStage;
		live: ScanRead[];
		projectName: string;
		onAdd: () => void;
		onDashboard: () => void;
	} = $props();

	const routes = useScopedRoutes();
	const steps = ['Project created', 'Add targets', 'First assessment', 'Review baseline'];
	const baseline = $derived(stage === 'baseline');
	const empty = $derived(stage === 'empty');
	const saved = $derived(stage === 'inventory');
	const interrupted = $derived(stage === 'failed' || stage === 'cancelled');
	const step = $derived(empty ? 1 : baseline ? 3 : 2);
	const canAdd = $derived(may(Feature.TARGETS));
	const bounty = $derived(capabilitiesStore.mode === InstanceMode.BugBounty);
	const summary = $derived(baselineSummary(overview));
	const scope = $derived(
		overview.targets_total === 1
			? overview.targets[0]?.value
			: plural(overview.targets_total, 'target')
	);
	const run = $derived(live.find((s) => s.status === stage));
	const ready = $derived(store.readiness?.worker_online);
	const severity = $derived(
		overview.risk.by_severity
			.filter((s) => s.count)
			.map((s) => s.count + ' ' + s.label.toLowerCase())
			.join(' · ')
	);
	const titles = {
		empty: 'Add your first target',
		inventory: 'Your inventory is saved',
		pending: 'Your first assessment is queued',
		running: 'Your first assessment is in progress',
		paused: 'Your first assessment is paused',
		failed: 'Your first assessment failed',
		cancelled: 'Your first assessment was cancelled',
		baseline: 'Your baseline is ready'
	};
	const description = $derived.by(() => {
		switch (stage) {
			case 'empty':
				if (!canAdd)
					return 'A project member with target access can add assets. You can explore the sample dashboard in the meantime.';
				return (
					(bounty
						? 'Choose an asset within the approved scope of your program.'
						: 'Choose a domain or another asset your team manages.') +
					(ready === false
						? ' You can save your inventory while the worker is offline.'
						: ' You can save the inventory before your first assessment.')
				);
			case 'inventory':
				if (!may(Feature.SCANS))
					return 'Your inventory is saved. A team member with assessment access can continue setup.';
				if (ready === false)
					return 'The worker is offline. Your inventory is safe. Once a worker is online, choose the first assessment from your inventory. Nothing starts automatically.';
				if (!ready)
					return 'Worker availability is unconfirmed. Check system readiness before continuing. No assessment is queued.';
				return (
					'Open your inventory to choose the first assessment for ' +
					scope +
					'. Nothing starts automatically.'
				);
			case 'running':
				return 'Your inventory will update as results arrive. You can leave this page and come back at any time.';
			case 'pending':
				return ready === false
					? 'Waiting for a worker to come online. Your saved inventory is available.'
					: 'Waiting for a worker. This page updates automatically.';
			case 'paused':
				return 'Your inventory is saved. Review activity for the latest status.';
			case 'failed':
			case 'cancelled':
				return 'Your inventory is saved, but the assessment did not finish. Review the activity before relying on partial results.';
			case 'baseline':
				return (
					summary.result +
					(summary.measured
						? ' Future assessments will show what changed.'
						: ' Review activity for details.')
				);
		}
	});
	let preview = $state(false);
	let paused = $state(false);
	const view = { lon: -44, lat: 29 };
	let refreshed = $state(false);
	let feedback: ReturnType<typeof setTimeout>;
	onMount(() => () => clearTimeout(feedback));
	function refresh() {
		liveScans.refresh();
		store.refresh();
		refreshed = true;
		clearTimeout(feedback);
		feedback = setTimeout(() => (refreshed = false), 2000);
	}
</script>

<div class="asm setupHome">
	<div class="topline">
		<h1>Attack surface</h1>
		<span class="sublabel"
			>{projectName}<span class="slash">/</span>{empty
				? 'Project setup'
				: baseline
					? 'First assessment complete'
					: scope}</span
		>
	</div>
	<section class="card setupHero" aria-label="Project setup">
		<div class="stepbar" aria-label="Setup progress">
			{#each steps as title, i (title)}
				{#if i}<i></i>{/if}
				<span
					class:done={i < step}
					class:active={step === i}
					aria-current={step === i ? 'step' : undefined}
				>
					<b aria-hidden="true"
						>{#if i < step}<Check class="i sm" />{:else}{i + 1}{/if}</b
					>
					{#if i < step}<span class="sr-only">Complete</span>{/if}
					{title}
				</span>
			{/each}
		</div>
		<div class="introbox">
			<div>
				<div class="row smalltitle">
					{#if baseline}<Sunrise class="i" />Daily briefing
					{:else if empty || saved}<Target class="i" />Target inventory
					{:else}<Layers class="i" />{interrupted
							? 'Assessment status'
							: 'Building your baseline'}{/if}
				</div>
				<div aria-live="polite">
					<h2>
						{empty && !canAdd
							? 'Waiting for the first target'
							: baseline && !summary.measured
								? 'Assessment complete'
								: titles[stage]}
					</h2>
					<p>{description}</p>
				</div>
				<div class="row acts">
					{#if empty}
						{#if canAdd}<Button variant="default" class="btn primary" onclick={onAdd}
								><Plus class="i" />Add target</Button
							>{/if}
						<Button
							variant={canAdd ? 'link' : 'default'}
							class={canAdd ? 'link' : 'btn primary'}
							onclick={() => (preview = true)}
							>Preview sample dashboard <ArrowRight class="i sm" /></Button
						>
					{:else if baseline}
						{#if summary.hasFindings}
							<Button
								variant="default"
								class="btn primary"
								href={routes.rows(Dim.VULNERABILITIES, '')}
								onclick={onDashboard}>Review findings <ArrowRight class="i sm" /></Button
							>
						{:else}
							<Button
								variant="default"
								class="btn primary"
								href={ROUTES.targets}
								onclick={onDashboard}>View inventory <ArrowRight class="i sm" /></Button
							>
						{/if}
						<Button variant="link" size="sm" class="link" onclick={onDashboard}
							>Open dashboard <ArrowRight class="i sm" /></Button
						>
					{:else if saved}
						{#if may(Feature.SCANS) && !ready}
							<Button
								variant="default"
								class="btn primary"
								disabled={store.loading}
								onclick={() => store.refresh()}
								><RefreshCw class="i sm" />{store.loading ? 'Checking…' : 'Check readiness'}</Button
							>
						{/if}
						<Button
							variant={may(Feature.SCANS) && !ready ? 'link' : 'default'}
							class={may(Feature.SCANS) && !ready ? 'link' : 'btn primary'}
							href={ROUTES.targets}
						>
							{ready && may(Feature.SCANS) ? 'Continue to inventory' : 'View inventory'}
							<ArrowRight class="i sm" /></Button
						>
						{#if canAdd}<Button variant="link" size="sm" class="link" onclick={onAdd}
								><Plus class="i sm" />Add target</Button
							>{/if}
						{#if may(Feature.SCANS)}<Button
								variant="link"
								size="sm"
								class="link"
								href={ROUTES.scans}>View activity <ArrowRight class="i sm" /></Button
							>{/if}
					{:else}
						<Button
							variant="default"
							class="btn primary"
							href={run ? ROUTES.scan(run.id) : ROUTES.scans}
							>View activity <ArrowRight class="i sm" /></Button
						>
						<Button variant="link" size="sm" class="link" href={ROUTES.targets}
							>View inventory <ArrowRight class="i sm" /></Button
						>
					{/if}
				</div>
			</div>
			<div class="rightpic">
				<World
					entries={[]}
					active={null}
					hovered={null}
					{view}
					{paused}
					hidden={preview}
					onRotate={() => (paused = true)}
					onPause={() => (paused = !paused)}
				/>
				<Button
					variant="ghost"
					size="icon-sm"
					class="ico motion-reduce:hidden"
					aria-label={paused ? 'Resume globe' : 'Pause globe'}
					onclick={() => (paused = !paused)}
				>
					{#if paused}<Play class="i sm" />{:else}<Pause class="i sm" />{/if}
				</Button>
			</div>
		</div>
	</section>
	<div class="setupcols">
		<section class="card">
			<div class="settitle">
				<h2>{empty || saved ? 'System readiness' : 'Assessment status'}</h2>
				<Button variant="link" size="sm" class="link" onclick={refresh} disabled={store.loading}>
					<RefreshCw
						class={['i sm', store.loading && 'motion-safe:animate-spin'].filter(Boolean).join(' ')}
					/>
					{store.loading
						? 'Refreshing'
						: refreshed && !store.error && !store.readinessFailed
							? 'Updated'
							: 'Refresh'}
				</Button>
			</div>
			{#if store.error}<p class="srow" role="alert">
					Update failed. Showing the last available status.
				</p>{/if}
			{#if empty || saved}
				<ReadinessStrip readiness={store.readiness} failed={store.readinessFailed} />
			{:else if baseline}
				<div class="srow">
					<i class="statusdot mint"></i>
					<div>
						<strong>Completed</strong>
						<p>Assessment complete for {summary.scope}.</p>
					</div>
				</div>
				<div class="srow">
					<i class="statusdot blue"></i>
					<div>
						<strong
							>{summary.checked
								? plural(overview.risk.total, 'open finding')
								: 'Findings not assessed'}</strong
						>
						<p>
							{summary.checked
								? severity || 'No open findings recorded for the assessed targets.'
								: 'Vulnerability coverage is unconfirmed.'}
						</p>
					</div>
				</div>
			{:else}
				<div class="srow">
					<i class="statusdot" style:color={interrupted ? 'var(--hi)' : 'var(--blue)'}></i>
					<div>
						<strong
							>{stage === 'pending'
								? 'Queued'
								: stage === 'running'
									? 'In progress'
									: stage[0].toUpperCase() + stage.slice(1)}</strong
						>
						<p>
							{interrupted
								? 'No completed baseline is available.'
								: 'The first results are pending. Coverage is still unknown.'}
						</p>
					</div>
				</div>
				<div class="srow">
					<i class="statusdot mint"></i>
					<div>
						<strong>Inventory saved</strong>
						<p>{plural(overview.targets_total, 'target')} in {projectName}</p>
					</div>
				</div>
			{/if}
		</section>
		<section class="card">
			<div class="settitle">
				<h2>{baseline ? 'What changes next' : 'What to expect'}</h2>
				{#if !empty && !baseline}<Button
						variant="link"
						size="sm"
						class="link"
						onclick={() => (preview = true)}>Preview sample dashboard</Button
					>{/if}
				{#if baseline}<Button variant="link" size="sm" class="link" href={ROUTES.targets}
						>View inventory</Button
					>{/if}
			</div>
			<div class="srow">
				<Layers class="i blue" />
				<div>
					<strong>{baseline ? 'Surface changes' : 'First assessment'}</strong>
					<p>
						{baseline
							? 'The next assessment can reveal new or retired assets.'
							: 'The first results establish your asset inventory and open findings.'}
					</p>
				</div>
			</div>
			<div class="srow">
				<Sunrise class="i blue" />
				<div>
					<strong>Daily briefing</strong>
					<p>See new critical findings, coverage gaps and web assets as your project changes.</p>
				</div>
			</div>
		</section>
	</div>
</div>
<SampleDashboard bind:open={preview} />
