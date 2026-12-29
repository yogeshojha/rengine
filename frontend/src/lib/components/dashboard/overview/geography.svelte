<script lang="ts">
	import { goto } from '$app/navigation';
	import type { Snippet } from 'svelte';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import { Button } from '$lib/components/ui/button';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import CountryFlag from '$lib/components/scans/results/country-flag.svelte';
	import { SurfaceDimension as Dim } from '$lib/config/surface';
	import { countryName } from '$lib/config/country-geo';
	import { plural, percentLabel } from '$lib/utilities/strings';
	import { useScopedRoutes } from '../scope-links';
	import World from './world.svelte';

	let {
		entries,
		expand,
		maximize,
		big = false,
		hidden = false,
		paused = $bindable(false),
		view,
		loading,
		failed
	}: {
		entries: { code: string; n: number }[];
		expand: Snippet;
		maximize: () => void;
		big?: boolean;
		hidden?: boolean;
		paused?: boolean;
		view: { lon: number; lat: number };
		loading: boolean;
		failed: boolean;
	} = $props();
	const routes = useScopedRoutes();
	const link = (code: string) => routes.rows(Dim.IPS, 'country:' + code.toUpperCase());
	let hovered = $state<string | null>(null);
	let active = $state<string | null>(null);
	let total = $derived(entries.reduce((n, e) => n + e.n, 0));
	let rest = $derived(entries.slice(3).reduce((n, e) => n + e.n, 0));
</script>

<div class="cap between">
	<div>
		<h2><button onclick={maximize}>IP geography</button></h2>
		<span class="sub"
			>{loading
				? 'Loading locations…'
				: failed
					? 'Locations unavailable'
					: plural(total, 'IP address', 'IP addresses') +
						' · ' +
						plural(entries.length, 'country', 'countries')}</span
		>
	</div>
	<div class="row">
		<Button
			variant="ghost"
			size="icon-sm"
			class="ico motion-reduce:hidden"
			aria-label={paused ? 'Resume globe' : 'Pause globe'}
			onclick={() => (paused = !paused)}
			>{#if paused}<Play class="i sm" />{:else}<Pause class="i sm" />{/if}</Button
		>
		{@render expand()}
	</div>
</div>
<div class="geowrap">
	<World
		{entries}
		{view}
		{active}
		bind:hovered
		{hidden}
		{paused}
		onRotate={() => {
			active = null;
			paused = true;
		}}
		onExpand={big ? undefined : maximize}
		onPause={() => (paused = !paused)}
		onPick={(code) => goto(link(code))}
	/>
	<ScrollArea class="ranks">
		{#each entries.slice(0, big ? entries.length : 3) as d (d.code)}
			<a
				href={link(d.code)}
				class="country"
				class:picked={(hovered ?? active) === d.code}
				onfocus={() => (active = d.code)}
				onblur={() => (active = null)}
				onmouseenter={() => (active = d.code)}
				onmouseleave={() => (active = null)}
			>
				<CountryFlag code={d.code} showCode={false} /><span>{countryName(d.code)}</span>
				<span class="countrybar"
					><i style:width={(100 * d.n) / Math.max(1, entries[0].n) + '%'}></i></span
				><b>{d.n}</b>
				<small class="mut">{percentLabel((d.n / total) * 100)}</small><ChevronRight class="i sm" />
			</a>
		{/each}
	</ScrollArea>
</div>
<div class="foot between">
	<span
		>{!big && rest
			? rest + ' in ' + plural(entries.length - 3, 'more country', 'more countries')
			: 'Addresses with a country'}</span
	>
	{#if big}<Button variant="link" size="sm" class="link" href={routes.rows(Dim.IPS, '')}
			>IP addresses <ArrowRight /></Button
		>
	{:else}<Button variant="link" size="sm" class="link" onclick={maximize}
			>Explore map <ArrowRight /></Button
		>{/if}
</div>
