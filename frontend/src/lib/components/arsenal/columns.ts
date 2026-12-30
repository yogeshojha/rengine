import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const CHECK_LEAD_COLUMNS: TableColumn[] = [
	{ key: 'check', label: 'Template', width: 'min-w-0 contain-inline-size sm:min-w-72', grow: true }
];

export const CHECK_COLUMNS: TableColumn[] = [
	{ key: 'severity', label: 'Severity', width: 'w-[5.5rem]' },
	{ key: 'set', label: 'Template set', width: 'w-[9.5rem]' },
	{ key: 'protocol', label: 'Protocol', width: 'w-[5rem]' },
	{ key: 'requests', label: 'Requests', width: 'w-[4.5rem]', align: 'right' }
];

export const WORDLIST_LEAD_COLUMNS: TableColumn[] = [
	{
		key: 'wordlist',
		label: 'Wordlist',
		width: 'min-w-0 contain-inline-size sm:min-w-64',
		grow: true
	}
];

export const WORDLIST_COLUMNS: TableColumn[] = [
	{ key: 'kind', label: 'Kind', width: 'w-[8.5rem]' },
	{ key: 'origin', label: 'Origin', width: 'w-[4.5rem]' },
	{ key: 'words', label: 'Words', width: 'w-[5rem]', align: 'right' },
	{ key: 'size', label: 'Size', width: 'w-[5rem]', align: 'right' },
	{ key: 'updated', label: 'Updated', width: 'w-[5rem]' }
];
