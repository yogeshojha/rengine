import AppWindowIcon from '@lucide/svelte/icons/app-window';
import AsteriskIcon from '@lucide/svelte/icons/asterisk';
import BinaryIcon from '@lucide/svelte/icons/binary';
import BrainIcon from '@lucide/svelte/icons/brain';
import BanknoteIcon from '@lucide/svelte/icons/banknote';
import BadgeDollarSignIcon from '@lucide/svelte/icons/badge-dollar-sign';
import FilePenIcon from '@lucide/svelte/icons/file-pen';
import ScrollTextIcon from '@lucide/svelte/icons/scroll-text';
import CircleCheckIcon from '@lucide/svelte/icons/circle-check';
import CircleHelpIcon from '@lucide/svelte/icons/circle-help';
import DoorClosedIcon from '@lucide/svelte/icons/door-closed';
import DoorOpenIcon from '@lucide/svelte/icons/door-open';
import MinusIcon from '@lucide/svelte/icons/minus';
import OctagonAlertIcon from '@lucide/svelte/icons/octagon-alert';
import PlusIcon from '@lucide/svelte/icons/plus';
import ListPlusIcon from '@lucide/svelte/icons/list-plus';
import CpuIcon from '@lucide/svelte/icons/cpu';
import FileCodeIcon from '@lucide/svelte/icons/file-code';
import FileSignatureIcon from '@lucide/svelte/icons/file-signature';
import GlobeIcon from '@lucide/svelte/icons/globe';
import LinkIcon from '@lucide/svelte/icons/link';
import NetworkIcon from '@lucide/svelte/icons/network';
import ServerIcon from '@lucide/svelte/icons/server';
import ShapesIcon from '@lucide/svelte/icons/shapes';
import SmartphoneIcon from '@lucide/svelte/icons/smartphone';

import type { Tab } from '$lib/components/count-tabs.svelte';
import type { IconComponent } from '$lib/config/icons';
import {
	EventTone,
	ProgramState,
	ScopeFilter,
	ScopeState,
	SubmissionState
} from '$lib/types/bounty-program';

export const ASSET_ICONS: Record<string, IconComponent> = {
	globe: GlobeIcon,
	asterisk: AsteriskIcon,
	link: LinkIcon,
	server: ServerIcon,
	network: NetworkIcon,
	shapes: ShapesIcon,
	smartphone: SmartphoneIcon,
	'app-window': AppWindowIcon,
	'file-code': FileCodeIcon,
	binary: BinaryIcon,
	brain: BrainIcon,
	cpu: CpuIcon,
	'file-signature': FileSignatureIcon,
	'circle-help': CircleHelpIcon,
	'list-plus': ListPlusIcon,
	plus: PlusIcon,
	minus: MinusIcon,
	'circle-check': CircleCheckIcon,
	'octagon-alert': OctagonAlertIcon,
	'door-open': DoorOpenIcon,
	'door-closed': DoorClosedIcon,
	banknote: BanknoteIcon,
	'badge-dollar-sign': BadgeDollarSignIcon,
	'file-pen': FilePenIcon,
	'scroll-text': ScrollTextIcon
};

export const EVENT_TONE: Record<string, string> = {
	[EventTone.Info]: 'text-info',
	[EventTone.Warning]: 'text-warning',
	[EventTone.Muted]: 'text-muted-foreground'
};

export const EVENT_TONE_BG: Record<string, string> = {
	[EventTone.Info]: 'bg-info/10',
	[EventTone.Warning]: 'bg-warning/10',
	[EventTone.Muted]: 'bg-muted'
};

export function assetIcon(icon: string): IconComponent {
	return ASSET_ICONS[icon] ?? CircleHelpIcon;
}

export const PROGRAM_STATE_LABELS: Record<ProgramState, string> = {
	[ProgramState.Public]: 'Public',
	[ProgramState.Private]: 'Private'
};

export const SUBMISSION_STATE_LABELS: Record<SubmissionState, string> = {
	[SubmissionState.Open]: 'Open',
	[SubmissionState.Paused]: 'Paused',
	[SubmissionState.Closed]: 'Closed',
	[SubmissionState.Unknown]: 'Not reported'
};

export enum RewardFilter {
	Bounty = 'bounty',
	Vdp = 'vdp'
}

export const REWARD_LABELS: Record<RewardFilter, string> = {
	[RewardFilter.Bounty]: 'Bounty',
	[RewardFilter.Vdp]: 'VDP'
};

export const SCOPE_FILTER_LABELS: Record<ScopeFilter, string> = {
	[ScopeFilter.Importable]: 'Scannable assets',
	[ScopeFilter.None]: 'No scope recorded'
};

export enum ScopeGap {
	NotShared = 'not_shared',
	NotFetched = 'not_fetched',
	Empty = 'empty'
}

export const SCOPE_GAP_LABELS: Record<ScopeGap, string> = {
	[ScopeGap.NotShared]: 'Scope not shared',
	[ScopeGap.NotFetched]: 'Scope not fetched',
	[ScopeGap.Empty]: 'No structured scope'
};

// under the In scope column
export const SCOPE_GAP_CELL_LABELS: Record<ScopeGap, string> = {
	[ScopeGap.NotShared]: 'Not shared',
	[ScopeGap.NotFetched]: 'Not fetched',
	[ScopeGap.Empty]: 'None'
};

export const SOURCE_LABELS: Record<string, string> = {
	api: 'Platform API',
	feed: 'Bounty Targets feed'
};

export const SOURCE_NOTES: Record<string, string> = {
	api: 'Read from the platform API. Includes private programs.',
	feed: 'Public programs republished by arkadiyt/bounty-targets-data. Public scope only.'
};

const PAYOUT_FORMAT = new Intl.NumberFormat('en', {
	notation: 'compact',
	maximumFractionDigits: 1
});

export function formatPayout(
	min: number | null,
	max: number | null,
	currency: string | null
): string | null {
	if (!max && !min) return null;
	const symbol = !currency ? '' : currency.toUpperCase() === 'USD' ? '$' : `${currency} `;
	if (min && max && min !== max)
		return `${symbol}${PAYOUT_FORMAT.format(min)}–${PAYOUT_FORMAT.format(max)}`;
	if (max) return `up to ${symbol}${PAYOUT_FORMAT.format(max)}`;
	return `from ${symbol}${PAYOUT_FORMAT.format(min ?? 0)}`;
}

export const SCOPE_STATE_LABELS: Record<ScopeState, string> = {
	[ScopeState.InScope]: 'In scope',
	[ScopeState.OutOfScope]: 'Out of scope'
};

export const SCOPE_TABS: Tab[] = [
	{ key: 'all', label: 'All scope' },
	...[ScopeState.InScope, ScopeState.OutOfScope].map((s) => ({
		key: s,
		label: SCOPE_STATE_LABELS[s]
	}))
];

export const PROGRAM_SORTS = [
	{ value: 'age', label: 'Newest' },
	{ value: 'name', label: 'Name' },
	{ value: 'payout', label: 'Highest payout' },
	{ value: 'reports', label: 'Most reports', account: true }
] as const;

/** Sorts offered to a viewer. */
export function programSorts(holdsAccount: boolean) {
	return PROGRAM_SORTS.filter((s) => holdsAccount || !('account' in s));
}

export const DEFAULT_PROGRAM_SORT = PROGRAM_SORTS[0].value;

export const SYNC_INTERVAL_LABELS: Record<string, string> = {
	off: 'Manual only',
	six_hours: 'Every 6 hours',
	daily: 'Every day',
	weekly: 'Every week'
};

export const REFRESH_POLL_MS = 2000;
export const REFRESH_POLLS = 30;
export const EVENT_PAGE_SIZE = 50;
export const PROGRAM_PAGE_SIZE = 25;

export const MAX_IMPORT_TAGS = 10;
