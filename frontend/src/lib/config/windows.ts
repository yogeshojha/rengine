export const WINDOWS = {
	'24h': { key: '24h', label: '24h', words: '24 hours', days: 1 },
	'7d': { key: '7d', label: '7d', words: '7 days', days: 7 },
	'14d': { key: '14d', label: '14d', words: '14 days', days: 14 },
	'30d': { key: '30d', label: '30d', words: '30 days', days: 30 }
} as const;
export type WindowKey = keyof typeof WINDOWS;

export const windows = <K extends WindowKey>(...keys: K[]): (typeof WINDOWS)[K][] =>
	keys.map((k) => WINDOWS[k]);
