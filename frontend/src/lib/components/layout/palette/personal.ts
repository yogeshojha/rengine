import { STORAGE_KEYS } from '$lib/config/storage-keys';
import type { PaletteCommand } from '$lib/config/command-palette';

const HISTORY_LIMIT = 32;
const SUGGESTION_LIMIT = 4;
const PIN_LIMIT = 3;

export interface Preferences {
	pins: string[];
	history: string[];
}

export function preferenceKey(user?: string, project?: string) {
	return user && project ? [STORAGE_KEYS.palettePreferences, user, project].join(':') : null;
}

export function preferences(key: string | null): Preferences {
	if (key)
		try {
			const parsed = JSON.parse(localStorage.getItem(key) ?? 'null');
			const strings = (v: unknown, n: number): string[] =>
				Array.isArray(v) ? v.filter((id) => typeof id === 'string').slice(0, n) : [];
			return {
				pins: [...new Set(strings(parsed?.pins, PIN_LIMIT))],
				history: strings(parsed?.history, HISTORY_LIMIT)
			};
		} catch {
			/* Storage is optional. */
		}
	return { pins: [], history: [] };
}

export function savePreferences(key: string | null, prefs: Preferences) {
	if (!key) return false;
	try {
		if (prefs.history.length || prefs.pins.length) localStorage.setItem(key, JSON.stringify(prefs));
		else localStorage.removeItem(key);
		return true;
	} catch {
		return false;
	}
}

// Learn navigation and review choices only. Never suggest a mutation from history.
export function personalizable(command: PaletteCommand) {
	return (
		command.group === 'pages' ||
		command.group === 'views' ||
		command.group === 'projects' ||
		command.suggest !== undefined
	);
}

export function remember(prefs: Preferences, command: PaletteCommand): Preferences {
	if (!personalizable(command)) return prefs;
	return { ...prefs, history: [command.id, ...prefs.history].slice(0, HISTORY_LIMIT) };
}

export function togglePin(prefs: Preferences, id: string): Preferences | null {
	if (prefs.pins.includes(id)) return { ...prefs, pins: prefs.pins.filter((p) => p !== id) };
	return prefs.pins.length >= PIN_LIMIT ? null : { ...prefs, pins: [...prefs.pins, id] };
}

// The most recent selection has the strongest weight. Repeated selections accumulate.
function affinity(history: string[], id: string) {
	return history.reduce((sum, item, index) => (item === id ? sum + 1 / (1 + index / 4) : sum), 0);
}

export function homeGroups(commands: PaletteCommand[], prefs: Preferences) {
	const pins = prefs.pins.flatMap((id) => commands.filter((c) => c.id === id && personalizable(c)));
	const ranked = commands
		.filter((c) => personalizable(c) && !pins.includes(c) && !c.current)
		.map((command) => ({ command, usage: affinity(prefs.history, command.id) }));
	const score = (entry: (typeof ranked)[number]) =>
		(entry.command.suggest ?? 0) + Math.min(35, entry.usage * 24);
	const candidates = ranked.filter((entry) => score(entry) > 0).sort((a, b) => score(b) - score(a));
	const suggested = candidates.slice(0, SUGGESTION_LIMIT);
	// Reserve one slot for the strongest personal preference. Opening a high-priority
	// review should not crowd out a frequently used view when more alerts arrive.
	const familiar = ranked.reduce((best, row) => (row.usage > best.usage ? row : best), ranked[0]);
	if (familiar?.usage && !suggested.includes(familiar)) suggested[SUGGESTION_LIMIT - 1] = familiar;
	const quick = commands.filter(
		(c) =>
			(c.group === 'create' || c.id === 'scan:start' || c.id === 'page:copy-link') &&
			!pins.includes(c) &&
			!suggested.some((row) => row.command === c)
	);
	return {
		pins,
		suggested: suggested.map(({ command, usage }) => ({
			...command,
			hint: command.hint || (usage ? 'Recently used' : undefined)
		})),
		quick
	};
}

const words = (s: string) => s.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];

// One insertion, deletion, substitution or adjacent transposition in a longer word.
function closeWord(a: string, b: string) {
	if (a.length < 4 || Math.abs(a.length - b.length) > 1) return false;
	if (a.length > b.length) [a, b] = [b, a];
	let i = 0;
	while (i < a.length && a[i] === b[i]) i++;
	if (a.length !== b.length) return a.slice(i) === b.slice(i + 1);
	return (
		a.slice(i + 1) === b.slice(i + 1) ||
		(a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2))
	);
}

function matchScore(command: PaletteCommand, query: string) {
	const label = command.label.toLowerCase();
	if (label === query) return 100;
	if (label.startsWith(query)) return 90;
	const hay = [label, command.hint, command.keywords].join(' ').toLowerCase();
	const terms = words(query);
	if (!terms.length) return hay.includes(query) ? 60 : 0;
	if (terms.every((t) => label.includes(t))) return 80;
	if (terms.every((t) => hay.includes(t))) return 65;
	if (!personalizable(command)) return 0;
	const tokens = words(label + ' ' + (command.keywords ?? ''));
	if (
		query.length >= 2 &&
		words(label)
			.map((t) => t[0])
			.join('') === query
	)
		return 55;
	return terms.every((t) => hay.includes(t) || tokens.some((word) => closeWord(t, word))) ? 40 : 0;
}

export function rankCommands(commands: PaletteCommand[], term: string, prefs: Preferences) {
	const query = term.trim().toLowerCase();
	if (!query) return commands;
	return commands
		.map((command) => ({
			command,
			match: matchScore(command, query),
			priority:
				(prefs.pins.includes(command.id) ? 10 : 0) +
				affinity(prefs.history, command.id) +
				(command.suggest ?? 0) / 100
		}))
		.filter((row) => row.match > 0)
		.sort((a, b) => b.match - a.match || b.priority - a.priority)
		.map((row) => row.command);
}
