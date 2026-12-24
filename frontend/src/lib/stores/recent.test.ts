import { it, expect, vi, afterEach, beforeEach } from 'vitest';
import { historyKey, recent } from './recent.svelte';
import { SURFACE_ORDER } from '$lib/config/surface';
import { STORAGE_KEYS } from '$lib/config/storage-keys';

beforeEach(() => {
	const data: Record<string, string> = {};
	vi.stubGlobal(
		'localStorage',
		Object.defineProperties(data, {
			getItem: { value: (k: string) => data[k] },
			setItem: { value: (k: string, v: string) => (data[k] = v) },
			removeItem: { value: (k: string) => delete data[k] }
		})
	);
});
afterEach(() => vi.unstubAllGlobals());
const base = SURFACE_ORDER[0].recentsKey;
it('separates visits and searches by user and project and clears only the signed-out account', () => {
	for (const [user, project] of [
		['u', 'a'],
		['u', 'b'],
		['v', 'a']
	]) {
		recent.record(user, project, { id: 'item', label: user + project, kind: 'target' });
		recent.write(historyKey(base, user, project), [user + project]);
	}
	recent.record('u', 'a', { id: 'item', label: 'Updated', kind: 'target' });
	expect(recent.opened('u', 'a').map((v) => v.label)).toEqual(['Updated']);
	expect(recent.searches('u', 'a').map((v) => v.query)).toEqual(['ua']);
	recent.reset('u');
	expect(recent.opened('u', 'a')).toEqual([]);
	expect(recent.searches('u', 'b')).toEqual([]);
	expect(recent.opened('v', 'a')[0].label).toBe('va');
	expect(recent.searches('v', 'a')[0].query).toBe('va');
});
it('ignores unowned history, malformed visits and missing identities', () => {
	recent.write(base, ['legacy']);
	recent.write(historyKey(STORAGE_KEYS.paletteRecents, 'u', 'a'), [
		{},
		null,
		{ kind: 'other', id: '1', label: 'bad' }
	]);
	expect(recent.searches('u', 'a')).toEqual([]);
	expect(recent.opened('u', 'a')).toEqual([]);
	expect(historyKey(base, undefined, 'a')).toBeNull();
});
