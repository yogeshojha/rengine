import { describe, expect, it } from 'vitest';
import {
	CELL_PX,
	LABEL_GAP_PX,
	LABEL_PX,
	cellLeft,
	firstLabelLeft,
	stripLead
} from './timeline-columns';

const runs = (n: number) =>
	Array.from({ length: n }, (_, i) => ({
		started_at: `2026-09-${String(i + 1).padStart(2, '0')}T12:00:00`
	}));

const lastLabelLeft = (n: number, px = CELL_PX) => cellLeft(n - 1, px) + px - LABEL_PX;

describe('timeline strip labels', () => {
	it('keeps the first label over its cell on a strip that holds both', () => {
		expect(firstLabelLeft(runs(8))).toBe(0);
		expect(firstLabelLeft(runs(25))).toBe(0);
	});

	it('moves the first label clear of the last one on a short strip', () => {
		for (const n of [2, 3, 7]) {
			const left = firstLabelLeft(runs(n));
			expect(left).toBeLessThan(0);
			expect(left + LABEL_PX + LABEL_GAP_PX).toBe(lastLabelLeft(n));
		}
	});

	it('places one run with no first label offset', () => {
		expect(firstLabelLeft(runs(1))).toBe(0);
		expect(firstLabelLeft([])).toBe(0);
	});

	it('leads a short strip by the room both labels take', () => {
		expect(stripLead(runs(2))).toBe(-firstLabelLeft(runs(2)));
		expect(stripLead(runs(2), 18)).toBe(-firstLabelLeft(runs(2), 18));
		expect(stripLead(runs(1))).toBe(LABEL_PX - CELL_PX);
		expect(stripLead(runs(8))).toBe(0);
	});
});
