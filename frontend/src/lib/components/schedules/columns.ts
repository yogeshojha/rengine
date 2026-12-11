import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const SCHEDULE_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'schedule',
		label: 'Schedule',
		width: 'min-w-0 contain-inline-size sm:min-w-60',
		grow: true
	}
];

export const SCHEDULE_COLUMNS: TableColumn[] = [
	{ key: 'cadence', label: 'Cadence', width: 'w-[10.5rem]' },
	{ key: 'targets', label: 'Targets', width: 'w-[10.5rem]' },
	{ key: 'engine', label: 'Engine', width: 'w-[8rem]' },
	{ key: 'next', label: 'Next run', width: 'w-[6.5rem]' },
	{ key: 'last', label: 'Last run', width: 'w-[5.5rem]' }
];
