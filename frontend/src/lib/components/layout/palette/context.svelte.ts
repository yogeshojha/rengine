import { getContext, setContext } from 'svelte';
import { SvelteSet } from 'svelte/reactivity';
import type { PaletteCommand } from '$lib/config/command-palette';

type Provider = () => PaletteCommand[];
const key = Symbol('palette');

export function providePalette() {
	setContext(key, new SvelteSet<Provider>());
}

// The layout owns the registry. A route's actions disappear with its components.
export function registerCommands(provider: Provider) {
	const registry = getContext<SvelteSet<Provider> | undefined>(key);
	$effect(() => {
		if (!registry) return;
		registry.add(provider);
		return () => {
			registry.delete(provider);
		};
	});
}

export function usePageCommands() {
	const registry = getContext<SvelteSet<Provider> | undefined>(key);
	return () => (registry ? Array.from(registry).flatMap((read) => read()) : []);
}
