import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const PROGRAM_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'program',
		label: 'Program',
		sort: 'name',
		width: 'min-w-0 contain-inline-size sm:min-w-72',
		grow: true
	}
];

export const PROGRAM_COLUMNS: TableColumn[] = [
	{ key: 'platform', label: 'Platform', width: 'w-[7rem]' },
	{ key: 'in', label: 'In scope', width: 'w-[4.5rem]', align: 'right' },
	{ key: 'out', label: 'Out of scope', width: 'w-[5.5rem]', align: 'right' },
	{ key: 'scannable', label: 'Scannable', width: 'w-[5rem]', align: 'right' },
	{ key: 'reward', label: 'Reward', sort: 'payout', width: 'w-[6rem]' },
	{ key: 'since', label: 'Since', sort: 'age', width: 'w-[5rem]' },
	{ key: 'harbor', label: 'Safe harbor', width: 'w-[5.5rem]' }
];

// the direction each program sort runs in
export const PROGRAM_SORT_DIR: Record<string, 1 | -1> = { name: 1, payout: -1, age: -1 };
