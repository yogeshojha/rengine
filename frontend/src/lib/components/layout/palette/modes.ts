import { COMMAND_PREFIX } from '$lib/utilities/palette';
import type { PaletteGroup } from '$lib/config/command-palette';

export const modes: { prefix: string; label: string; group?: PaletteGroup }[] = [
	{ prefix: COMMAND_PREFIX, label: 'Commands' },
	{ prefix: '@', label: 'Projects', group: 'projects' },
	{ prefix: '#', label: 'Saved dashboard views', group: 'views' },
	{ prefix: '/', label: 'Pages', group: 'pages' },
	{ prefix: '?', label: 'Shortcuts' }
];

export function parseInput(raw: string) {
	const input = raw.trim();
	const mode = modes.find((m) => input.startsWith(m.prefix));
	return { mode, term: mode ? input.slice(1).trimStart() : input };
}
