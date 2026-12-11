import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const CONTEXT_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'context',
		label: 'Context',
		sort: 'name',
		width: 'min-w-0 contain-inline-size sm:min-w-64',
		grow: true
	}
];

export const CONTEXT_COLUMNS: TableColumn[] = [
	{ key: 'auth', label: 'Authentication', width: 'w-[9rem]' },
	{ key: 'overrides', label: 'Overrides', width: 'w-[16rem]' },
	{ key: 'proxy', label: 'Proxy', width: 'w-[6.5rem]' },
	{ key: 'usage', label: 'Used', sort: 'usage', width: 'w-[8.5rem]' }
];

// the facets drawn as their own column
export const CONTEXT_COLUMN_FACETS = ['auth', 'proxy'];
