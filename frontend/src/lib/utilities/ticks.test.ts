import { describe, expect, it } from 'vitest';
import { countTicks } from './ticks';

describe('countTicks', () => {
	it('returns whole numbers', () => {
		for (const max of [1, 2, 3, 4, 7, 9, 13, 60, 250, 1234, 98765]) {
			expect(countTicks(max).every(Number.isInteger)).toBe(true);
		}
	});

	it('never repeats a tick', () => {
		for (const max of [1, 2, 3, 5, 11, 400]) {
			const ticks = countTicks(max);
			expect(new Set(ticks).size).toBe(ticks.length);
		}
	});

	it('starts at zero and stays inside the maximum', () => {
		expect(countTicks(1)).toEqual([0, 1]);
		expect(countTicks(4)).toEqual([0, 2, 4]);
		expect(countTicks(60)).toEqual([0, 20, 40, 60]);
		expect(countTicks(7)).toEqual([0, 5]);
	});

	it('answers an empty series with zero alone', () => {
		expect(countTicks(0)).toEqual([0]);
		expect(countTicks(-3)).toEqual([0]);
	});
});
