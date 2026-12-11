import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const REQUEST_LEAD_COLUMNS: TableColumn[] = [
	{ key: 'status', label: 'Status', width: 'w-14' },
	{ key: 'request', label: 'Request', width: 'min-w-0 contain-inline-size sm:min-w-64', grow: true }
];

export const REQUEST_COLUMNS: TableColumn[] = [
	{ key: 'host', label: 'Host', width: 'w-[11rem]' },
	{ key: 'source', label: 'Source', width: 'w-[4.5rem]' },
	{ key: 'hits', label: 'Requests', width: 'w-[4.5rem]', align: 'right' },
	{ key: 'seen', label: 'Last seen', width: 'w-[4.5rem]' }
];

export const DOMAIN_LEAD_COLUMNS: TableColumn[] = [
	{ key: 'domain', label: 'Domain', width: 'min-w-0 contain-inline-size sm:min-w-64', grow: true }
];

export const DOMAIN_REASON_COLUMN: TableColumn = {
	key: 'reason',
	label: 'Seen as',
	width: 'w-[12rem]'
};

export const DOMAIN_COLUMNS: TableColumn[] = [
	{ key: 'hosts', label: 'Hosts', width: 'w-[3.5rem]', align: 'right' },
	{ key: 'requests', label: 'Requests', width: 'w-[4.5rem]', align: 'right' },
	{ key: 'first', label: 'First seen', width: 'w-[4.5rem]' },
	{ key: 'last', label: 'Last seen', width: 'w-[4.5rem]' }
];
