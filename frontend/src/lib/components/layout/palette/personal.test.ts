import { describe, it, expect, vi, afterEach } from 'vitest';
import Keyboard from '@lucide/svelte/icons/keyboard';
import type { PaletteCommand } from '$lib/config/command-palette';
import {
	homeGroups,
	preferences,
	preferenceKey,
	savePreferences,
	remember,
	togglePin,
	rankCommands
} from './personal';
import { parseInput } from './modes';

const blank = preferences(null);
function page(label: string, suggest = 0): PaletteCommand {
	return { id: label, label, group: 'pages', icon: Keyboard, suggest, run: vi.fn() };
}
const names = (items: PaletteCommand[]) => items.map((c) => c.label);

describe('Personal suggestions', () => {
	afterEach(() => vi.unstubAllGlobals());
	it('uses only available commands and avoids repeats', () => {
		const current = { ...page('Dashboard', 100), current: true };
		const copy = { ...page('Copy link', 35), id: 'page:copy-link' };
		const rows = homeGroups([current, copy, page('Briefing', 90)], {
			pins: ['page:copy-link', 'Deleted view'],
			history: ['Dashboard', 'Briefing']
		});
		expect(names(rows.pins)).toEqual(['Copy link']);
		expect(names(rows.suggested)).toEqual(['Briefing']);
		expect(rows.quick).toEqual([]);
	});
	it('reserves space for learned navigation alongside urgent reviews', () => {
		const commands = [
			page('Notes'),
			page('My queue', 98),
			page('Briefing', 90),
			page('Coverage', 55),
			page('Inbox', 50)
		];
		expect(names(homeGroups(commands, blank).suggested)).toEqual([
			'My queue',
			'Briefing',
			'Coverage',
			'Inbox'
		]);
		const used = remember(blank, commands[0]);
		expect(names(homeGroups(commands, used).suggested)).toEqual([
			'My queue',
			'Briefing',
			'Coverage',
			'Notes'
		]);
	});
	it('keeps a recently used view when alerts compete with previously opened reviews', () => {
		const rows = [
			page('Briefing', 90),
			page('Queue', 70),
			page('Coverage', 55),
			page('Inbox', 50),
			page('Midweek')
		];
		const prefs = { pins: [], history: ['Midweek', 'Briefing', 'Queue'] };
		expect(names(homeGroups(rows, prefs).suggested)).toEqual([
			'Briefing',
			'Queue',
			'Coverage',
			'Midweek'
		]);
		expect(homeGroups([], prefs).suggested).toEqual([]);
	});
	it('limits pins, removes pins and caps the recency window', () => {
		const full = { pins: ['1', '2', '3'], history: [] };
		expect(togglePin(full, '4')).toBeNull();
		expect(togglePin(full, '2')?.pins).toEqual(['1', '3']);
		let prefs = blank;
		for (let i = 0; i < 50; i++) prefs = remember(prefs, page(String(i)));
		expect(prefs.history.length).toBe(32);
		expect(prefs.history[0]).toBe('49');
	});
	it('does not learn, pin or guess a mutable action', () => {
		const command: PaletteCommand = {
			label: 'Delete view',
			id: 'delete',
			group: 'instance',
			run: vi.fn(),
			icon: Keyboard
		};
		expect(remember(blank, command)).toBe(blank);
		const old = { pins: ['delete'], history: ['delete'] };
		expect(homeGroups([command], old)).toEqual({ pins: [], suggested: [], quick: [] });
		expect(rankCommands([command], 'delte', old)).toEqual([]);
		expect(rankCommands([command], 'delete', blank)).toEqual([command]);
	});
	it('ranks exact labels ahead of usage and recognises aliases, initials and transpositions', () => {
		const commands = [
			page('Notes archive'),
			page('Notes'),
			{ ...page('Daily briefing'), keywords: 'morning unread' },
			page('Dashboard')
		];
		expect(
			names(
				rankCommands(commands, 'notes', { pins: ['Notes archive'], history: ['Notes archive'] })
			)
		).toEqual(['Notes', 'Notes archive']);
		for (const q of ['db', 'daily morn', 'brieifng'])
			expect(names(rankCommands(commands, q, blank))).toEqual(['Daily briefing']);
		expect(names(rankCommands(commands, 'dashbord', blank))).toEqual(['Dashboard']);
	});
	it('stores preferences per account and project, tolerating corrupt or disabled storage', () => {
		const storage = new Map<string, string>();
		vi.stubGlobal('localStorage', {
			getItem: (k: string) => storage.get(k),
			setItem: (k: string, v: string) => storage.set(k, v),
			removeItem: (k: string) => storage.delete(k)
		});
		const first = preferenceKey('a', '1')!;
		const prefs = { pins: ['Notes'], history: ['Weekly'] };
		expect(savePreferences(first, prefs)).toBe(true);
		expect(preferences(first)).toEqual(prefs);
		expect(preferences(preferenceKey('a', '2'))).toEqual(blank);
		expect(preferences(preferenceKey('b', '1'))).toEqual(blank);
		expect(preferenceKey('', '1')).toBeNull();
		storage.set(first, '{');
		expect(preferences(first)).toEqual(blank);
		vi.stubGlobal('localStorage', null);
		expect(savePreferences(first, prefs)).toBe(false);
		expect(preferences(first)).toEqual(blank);
	});
});

describe('Palette input', () => {
	it.each([
		['>', 'Commands'],
		['@', 'Projects'],
		['#', 'Saved dashboard views'],
		['/', 'Pages'],
		['?', 'Shortcuts']
	])('routes %s to %s', (prefix, label) => {
		const { mode, term } = parseInput('  ' + prefix + ' hello  ');
		expect(mode?.label).toBe(label);
		expect(term).toBe('hello');
	});
	it.each(['tag:weekly', 'https://example.test/', 'team@example.test', 'What changed today?'])(
		'preserves %s',
		(raw) => {
			expect(parseInput(raw)).toEqual({ mode: undefined, term: raw });
		}
	);
});
