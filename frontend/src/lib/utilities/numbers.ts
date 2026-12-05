const COUNT = new Intl.NumberFormat('en-US');
const COMPACT = new Intl.NumberFormat('en-US', { notation: 'compact' });

const COMPACT_FROM = 10_000;
export const COMPACT_FROM_SHORT = 1_000;

/** A count as `9,999`, then `12K` and `1.2M` from `threshold` up. */
export function compactCount(n: number, threshold = COMPACT_FROM): string {
	return Math.abs(n) < threshold ? COUNT.format(Math.round(n)) : COMPACT.format(n);
}

/** A number as `22,883`, grouped the same way in every browser locale. */
export function formatCount(n: number): string {
	return COUNT.format(n);
}
