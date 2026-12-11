import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { keepsSelection } from './selection';

const source = readFileSync(join(import.meta.dirname, 'toggle-group.svelte'), 'utf8');

describe('toggle group selection', () => {
	it('keeps the value of a single group when its selected item is pressed', () => {
		expect(keepsSelection('all', '')).toBe(true);
	});

	it('lets a single group take a value', () => {
		expect(keepsSelection('all', 'latest')).toBe(false);
		expect(keepsSelection('', 'latest')).toBe(false);
		expect(keepsSelection(undefined, '')).toBe(false);
	});

	it('lets a multiple group empty', () => {
		expect(keepsSelection(['pdf'], [])).toBe(false);
	});

	it('guards the value binding of the group', () => {
		expect(source).toContain('if (!keepsSelection(value, next)) value = next;');
	});
});
