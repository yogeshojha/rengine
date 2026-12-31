import { describe, expect, it } from 'vitest';
import { DEFAULT_ENGINE_KEY, defaultEngine } from './scan-engine';

describe('defaultEngine', () => {
	it('picks the default built-in wherever it sits', () => {
		const engines = [
			{ id: 'a', builtin_key: 'passive_recon' },
			{ id: 'b', builtin_key: null },
			{ id: 'c', builtin_key: DEFAULT_ENGINE_KEY }
		];
		expect(defaultEngine(engines)?.id).toBe('c');
	});

	it('falls back to the first engine', () => {
		expect(defaultEngine([{ id: 'a', builtin_key: null }])?.id).toBe('a');
		expect(defaultEngine([])).toBeUndefined();
	});
});
