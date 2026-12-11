import type { TableColumn } from '../table/columns';
import { RenderSort, TimelineSort } from '$lib/config/timeline';
import { sharesDay } from '$lib/utilities/dates';

export const TIMELINE_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'name',
		label: 'Web asset',
		sort: TimelineSort.NAME,
		width: 'min-w-0 flex-[2] contain-inline-size sm:min-w-64'
	}
];

export const TIMELINE_COLUMNS: TableColumn[] = [
	{ key: 'strip', label: 'Scans', width: 'shrink-0' },
	{ key: 'state', label: 'Now', sort: TimelineSort.STATUS, width: 'w-32 shrink-0' },
	{ key: 'first', label: 'First seen', sort: TimelineSort.FIRST_SEEN, width: 'w-28 shrink-0' },
	{
		key: 'changes',
		label: 'Changes',
		sort: TimelineSort.CHANGES,
		align: 'right',
		width: 'w-16 shrink-0'
	},
	{ key: 'last', label: 'Last change', sort: TimelineSort.LAST_CHANGE, width: 'w-56 shrink-0' }
];

export const RENDER_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'name',
		label: 'Web asset',
		sort: RenderSort.NAME,
		width: 'min-w-0 flex-[2] contain-inline-size sm:min-w-64'
	}
];

export const RENDER_COLUMNS: TableColumn[] = [
	{ key: 'strip', label: 'Scans', width: 'shrink-0' },
	{ key: 'now', label: 'Now', sort: RenderSort.STATUS, width: 'w-28 shrink-0' },
	{
		key: 'first',
		label: 'First screenshot',
		sort: RenderSort.FIRST_CAPTURED,
		width: 'w-28 shrink-0'
	},
	{
		key: 'changes',
		label: 'Changes',
		sort: RenderSort.CHANGES,
		align: 'right',
		width: 'w-16 shrink-0'
	},
	{ key: 'last', label: 'Last change', sort: RenderSort.LAST_CHANGE, width: 'w-56 shrink-0' }
];

export const CELL_PX = 10;
export const CELL_GAP_PX = 2;
export const LABEL_PX = 40;
export const TIME_PX = 58;
export const LABEL_GAP_PX = 6;
const LABEL_END_PX = 10;

type Run = { started_at: string | null };

/** The width a run's axis label is given: a time is wider than a day. */
export function labelPx(scans: Run[], index: number): number {
	return sharesDay(scans[index]?.started_at, scans[index - 1]?.started_at) ? TIME_PX : LABEL_PX;
}

/** Left edge of the first run's label: its own cell, or clear of the last run's label. */
export function firstLabelLeft(scans: Run[], px: number = CELL_PX): number {
	const last = scans.length - 1;
	if (last < 1) return 0;
	const lastLeft = cellLeft(last, px) + px - labelPx(scans, last);
	return Math.min(0, lastLeft - LABEL_GAP_PX - labelPx(scans, 0));
}

/** Left room a strip narrower than its first and last labels takes. */
export function stripLead(scans: Run[], px: number = CELL_PX): number {
	const last = scans.length - 1;
	if (last < 0) return 0;
	return Math.max(
		0,
		labelPx(scans, last) - cellLeft(last, px) - LABEL_END_PX,
		-firstLabelLeft(scans, px)
	);
}

export function stripWidth(cells: number, px: number = CELL_PX): number {
	return Math.max(0, cells * (px + CELL_GAP_PX) - CELL_GAP_PX);
}

export function cellLeft(index: number, px: number = CELL_PX): number {
	return index * (px + CELL_GAP_PX);
}

export function stepCell(key: string, current: number, count: number): number | null {
	if (count === 0) return null;
	if (key === 'ArrowLeft') return Math.max(0, current - 1);
	if (key === 'ArrowRight') return Math.min(count - 1, current + 1);
	if (key === 'Home') return 0;
	if (key === 'End') return count - 1;
	return null;
}
