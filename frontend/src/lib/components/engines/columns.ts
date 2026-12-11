import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const ENGINE_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'engine',
		label: 'Engine',
		sort: 'name',
		width: 'min-w-0 contain-inline-size sm:min-w-64',
		grow: true
	}
];

export const ENGINE_COLUMNS: TableColumn[] = [
	{ key: 'intensity', label: 'Intensity', width: 'w-[5.5rem]' },
	{ key: 'stages', label: 'Stages', width: 'w-[15rem]' },
	{ key: 'footprint', label: 'Footprint', width: 'w-[8rem]' },
	{ key: 'usage', label: 'Used', sort: 'usage', width: 'w-[8.5rem]' }
];
