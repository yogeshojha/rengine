import Boxes from '@lucide/svelte/icons/boxes';
import History from '@lucide/svelte/icons/history';
import Radio from '@lucide/svelte/icons/radio';
export const shortcuts = [
	{ key: 'activity', label: 'Activity', icon: History, keywords: 'timeline recent scans' },
	{ key: 'inventory', label: 'Asset inventory', icon: Boxes, keywords: 'assets coverage' },
	{ key: 'programs', label: 'Bug bounty updates', icon: Radio, keywords: 'programs scope changes' }
] as const;
export type Shortcut = (typeof shortcuts)[number]['key'];
