import type { TableColumn } from '$lib/components/scans/results/table/columns';

export const KEY_COL = {
	provider: 'min-w-0 flex-1',
	key: 'hidden w-[190px] shrink-0 @2xl/keys:block',
	status: 'w-[112px] shrink-0',
	tested: 'hidden w-[104px] shrink-0 @xl/keys:block',
	actions: 'flex w-[84px] shrink-0 justify-end'
} as const;

export const PROXY_COL = {
	proxy: 'min-w-0 flex-1',
	endpoint: 'hidden w-[230px] shrink-0 @2xl/proxies:block',
	contexts: 'hidden w-[96px] shrink-0 @xl/proxies:block',
	status: 'w-[128px] shrink-0',
	actions: 'flex w-8 shrink-0 justify-end'
} as const;

export const CHANNEL_COL = {
	channel: 'min-w-0 flex-1',
	events: 'hidden w-[190px] shrink-0 @2xl/channels:block',
	level: 'hidden w-[150px] shrink-0 @xl/channels:block',
	delivery: 'w-[140px] shrink-0',
	actions: 'flex w-8 shrink-0 justify-end'
} as const;

export const USER_COL = {
	user: 'min-w-0 flex-1',
	role: 'w-[104px] shrink-0',
	projects: 'hidden w-[200px] shrink-0 @lg/users:block',
	features: 'hidden w-[88px] shrink-0 @xl/users:block',
	twoFactor: 'hidden w-[104px] shrink-0 @2xl/users:block',
	created: 'hidden w-[120px] shrink-0 @3xl/users:block',
	actions: 'flex w-8 shrink-0 justify-end'
} as const;

export const CALL_COL = {
	when: 'w-[72px] shrink-0',
	feature: 'min-w-0 flex-1',
	model: 'hidden min-w-0 flex-1 @2xl/calls:block',
	input: 'hidden w-[104px] shrink-0 text-right @xl/calls:block',
	output: 'hidden w-[104px] shrink-0 text-right @xl/calls:block',
	cost: 'w-[56px] shrink-0 text-right',
	outcome: 'w-[56px] shrink-0'
} as const;

export const CONNECTION_COL = {
	use: 'flex w-4 shrink-0 items-center gap-2 @md/ai:w-[72px]',
	provider: 'min-w-0 flex-1',
	model: 'hidden w-[200px] shrink-0 @lg/ai:block',
	key: 'hidden w-[150px] shrink-0 @2xl/ai:block',
	status: 'w-[112px] shrink-0',
	actions: 'flex w-8 shrink-0 justify-end'
} as const;

export const USAGE_COL = {
	feature: 'min-w-0 flex-1',
	calls: 'w-[64px] shrink-0 text-right',
	cached: 'hidden w-[64px] shrink-0 text-right @2xl/usage:block',
	failed: 'hidden w-[64px] shrink-0 text-right @2xl/usage:block',
	input: 'hidden w-[104px] shrink-0 text-right @xl/usage:block',
	output: 'hidden w-[104px] shrink-0 text-right @xl/usage:block',
	cost: 'w-[72px] shrink-0 text-right'
} as const;

export const HEAD_ROW =
	'flex items-center gap-3 border-b bg-muted/20 px-4 py-2 text-2xs font-medium tracking-wide text-muted-foreground uppercase';

export const BODY_ROW =
	'flex items-center gap-3 border-b border-border/60 px-4 py-2.5 transition-colors last:border-b-0 hover:bg-muted/30';

export const GROUP_ROW =
	'border-b border-border/60 bg-muted/10 px-4 pt-3 pb-1.5 text-2xs font-semibold tracking-wide text-muted-foreground uppercase';

export const KEY_SKELETON: TableColumn[] = [
	{ key: 'provider', label: 'Provider', width: KEY_COL.provider },
	{ key: 'key', label: 'Key', width: KEY_COL.key },
	{ key: 'status', label: 'Status', width: KEY_COL.status },
	{ key: 'tested', label: 'Last tested', width: KEY_COL.tested },
	{ key: 'actions', label: '', width: KEY_COL.actions }
];

export const PROXY_SKELETON: TableColumn[] = [
	{ key: 'proxy', label: 'Proxy', width: PROXY_COL.proxy },
	{ key: 'endpoint', label: 'Endpoint', width: PROXY_COL.endpoint },
	{ key: 'contexts', label: 'Contexts', width: PROXY_COL.contexts },
	{ key: 'status', label: 'Status', width: PROXY_COL.status },
	{ key: 'actions', label: '', width: PROXY_COL.actions }
];

export const CHANNEL_SKELETON: TableColumn[] = [
	{ key: 'channel', label: 'Channel', width: CHANNEL_COL.channel },
	{ key: 'events', label: 'Events', width: CHANNEL_COL.events },
	{ key: 'level', label: 'Minimum level', width: CHANNEL_COL.level },
	{ key: 'delivery', label: 'Last delivery', width: CHANNEL_COL.delivery },
	{ key: 'actions', label: '', width: CHANNEL_COL.actions }
];

export const USER_SKELETON: TableColumn[] = [
	{ key: 'user', label: 'User', width: USER_COL.user },
	{ key: 'role', label: 'Role', width: USER_COL.role },
	{ key: 'projects', label: 'Projects', width: USER_COL.projects },
	{ key: 'features', label: 'Features', width: USER_COL.features },
	{ key: 'twoFactor', label: 'Two-factor', width: USER_COL.twoFactor },
	{ key: 'created', label: 'Added', width: USER_COL.created },
	{ key: 'actions', label: '', width: USER_COL.actions }
];
