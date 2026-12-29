<script lang="ts">
	import X from '@lucide/svelte/icons/x';
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import Sunrise from '@lucide/svelte/icons/sunrise';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import * as Dialog from '$lib/components/ui/dialog';
	import { formatDay } from '$lib/utilities/dates';
	import { countryName } from '$lib/config/country-geo';
	import Trend from '../overview/trend.svelte';
	import World from '../overview/world.svelte';
	import { chartView } from '../overview/report';

	let { open = $bindable() }: { open: boolean } = $props();
	// Deliberately self-contained. These fixtures never go through the project stores.
	const days = Array.from({ length: 7 }, (_, n) => ({ date: '2026-06-' + (15 + n) }));
	const series = [
		{ name: 'Added', color: 'var(--blue)', values: [3, 5, 2, 4, 8, 5, 3] },
		{ name: 'Retired', color: 'var(--mut)', values: [0, 2, 0, 1, 3, 1, 1] }
	];
	const entries = [
		{ code: 'US', n: 55 },
		{ code: 'GB', n: 21 },
		{ code: 'IN', n: 16 },
		{ code: 'DE', n: 12 }
	];
	const readings = [
		['New web assets', '3', 'One asset retired'],
		['Web assets', '286', 'Across 24 targets'],
		['IP addresses', '104', '4 countries'],
		['Open findings', '17', '2 high severity']
	];
	const globe = { lon: -40, lat: 33 };
	let chart = $state(chartView());
	let paused = $state(false);
	let active = $state<string | null>(null);
	let hovered = $state<string | null>(null);
	const selected = $derived(days.findIndex((d) => d.date === chart.date));
	const index = $derived(selected < 0 ? 6 : selected);
	function pick(code: string) {
		active = active === code ? null : code;
		paused = !!active;
	}
</script>

<Dialog.Root bind:open>
	<Dialog.Content size="full" class="asm sampleHome" showCloseButton={false}>
		<div class="between sampleHeader">
			<div>
				<Dialog.Title>Sample dashboard</Dialog.Title>
				<Dialog.Description class="sub"
					>Illustrative data only. Your project stays unchanged.</Dialog.Description
				>
			</div>
			<Button
				variant="ghost"
				size="icon-sm"
				class="ico"
				aria-label="Close sample dashboard"
				onclick={() => (open = false)}><X class="i" /></Button
			>
		</div>
		<ScrollArea class="min-h-0"
			><div class="sampleBody">
				<section class="card sampleBrief">
					<h2 class="row">
						<Sunrise class="i blue" />Daily briefing <span class="sub">Jun 21</span>
					</h2>
					<p>
						Three web assets appeared across two targets. The review queue has two high severity
						findings.
					</p>
				</section>
				<div class="metrics">
					{#each readings as row (row[0])}
						<div class="metric card">
							<span class="name">{row[0]}</span><span class="value">{row[1]}</span><span class="sub"
								>{row[2]}</span
							>
						</div>
					{/each}
				</div>
				<div class="pair">
					<section class="card changes">
						<div class="cap">
							<h2>Surface changes</h2>
							<span class="sub">Web assets · Last 7 days</span>
						</div>
						<Trend bind:view={chart} {days} {series} />
						<div class="foot between" aria-live="polite">
							<span>{formatDay(days[index].date)}</span>
							<span>{series[0].values[index]} added · {series[1].values[index]} retired</span>
						</div>
					</section>
					<section class="card geo">
						<div class="cap between">
							<h2>IP geography</h2>
							<Button
								variant="ghost"
								size="icon-sm"
								class="ico motion-reduce:hidden"
								aria-label={paused ? 'Resume globe' : 'Pause globe'}
								onclick={() => {
									active = null;
									paused = !paused;
								}}
							>
								{#if paused}<Play class="i sm" />{:else}<Pause class="i sm" />{/if}
							</Button>
						</div>
						<div class="geowrap">
							<World
								{entries}
								view={globe}
								{active}
								{paused}
								hidden={!open}
								bind:hovered
								onPick={pick}
								onPause={() => {
									active = null;
									paused = !paused;
								}}
								onRotate={() => {
									active = null;
									paused = true;
								}}
							/>
							<div class="sampleCountries">
								{#each entries as country (country.code)}
									<button
										aria-pressed={active === country.code}
										class:blue={hovered === country.code}
										onclick={() => pick(country.code)}
									>
										{countryName(country.code)} <b>{country.n}</b>
									</button>
								{/each}
							</div>
						</div>
					</section>
				</div>
			</div></ScrollArea
		>
		<div class="sampleFooter">
			<Button variant="outline" class="btn" onclick={() => (open = false)}>Back to setup</Button>
		</div>
	</Dialog.Content>
</Dialog.Root>
