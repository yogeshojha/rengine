import { describe, expect, it } from 'vitest';
import { secretGroupFrom, secretGroupings } from './secrets';
import { VALUE_GROUPING } from '$lib/config/secrets';

const DIMENSIONS = [
	{ key: VALUE_GROUPING, label: 'Value', description: '' },
	{ key: 'secret', label: 'Kind', description: '' },
	{ key: 'host', label: 'Web asset', description: '' }
];

describe('secretGroupings', () => {
	it('offers every grouping to a holder of Secret values', () => {
		expect(secretGroupings(DIMENSIONS, true).map((d) => d.key)).toEqual([
			VALUE_GROUPING,
			'secret',
			'host'
		]);
	});

	it('drops the value grouping when values are masked', () => {
		expect(secretGroupings(DIMENSIONS, false).map((d) => d.key)).toEqual(['secret', 'host']);
	});

	it('leaves the served list unchanged', () => {
		secretGroupings(DIMENSIONS, false);
		expect(DIMENSIONS).toHaveLength(3);
	});
});

describe('secretGroupFrom', () => {
	it('keeps the grouping a URL names', () => {
		expect(secretGroupFrom('host', false)).toBe('host');
		expect(secretGroupFrom(VALUE_GROUPING, true)).toBe(VALUE_GROUPING);
	});

	it('drops the value grouping when values are masked', () => {
		expect(secretGroupFrom(VALUE_GROUPING, false)).toBe('');
	});

	it('reads no grouping as none', () => {
		expect(secretGroupFrom(null, true)).toBe('');
		expect(secretGroupFrom('', false)).toBe('');
	});
});
