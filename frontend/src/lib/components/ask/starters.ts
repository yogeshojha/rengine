import type { EstateStarter } from '$lib/types/ask';
import { formatCount } from '$lib/utilities/numbers';

export const FEATURED = 3;

// Give each dimension a turn before repeating one, respecting catalog priority.
export function orderStarters(items: EstateStarter[]): EstateStarter[] {
	const first = items.filter(
		(s, i) => items.findIndex((other) => other.dimension === s.dimension) === i
	);
	return [...first, ...items.filter((s) => !first.includes(s))];
}

export function starterDetail(s: EstateStarter, targets: number) {
	const coverage =
		s.covered != null && targets > 1
			? `${formatCount(s.covered)} of ${formatCount(targets)} targets checked`
			: '';
	const warning = s.covered != null && s.covered < targets ? coverage : '';
	const top = s.cause;
	if (!top) return { warning, detail: warning ? '' : coverage };
	const total = s.capped ? '' : ` of ${formatCount(s.count)}`;
	const label = top.key === 'port' ? `port ${top.label}` : top.label;
	return { warning, detail: `${formatCount(top.count)}${total} on ${label}` };
}
