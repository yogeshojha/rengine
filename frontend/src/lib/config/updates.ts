// mirrors shared/definitions/updates.py

import type { CheckState } from '$lib/components/settings/status';
import type { Updates } from '$lib/types/updates';

export const UpdateStatus = {
	AVAILABLE: 'available',
	CURRENT: 'current',
	UNCHECKED: 'unchecked',
	OFF: 'off',
	UNSUPPORTED: 'unsupported'
} as const;
export type UpdateStatus = (typeof UpdateStatus)[keyof typeof UpdateStatus];

export const UPDATE_REFRESH_MS = 6 * 60 * 60 * 1000;

export const updateLabel = (security: boolean): string =>
	security ? 'Security update' : 'Update available';

export const availableLabel = (latest: string): string => `${latest} available`;

interface StatusView {
	check: (update: Updates) => CheckState;
	label: (update: Updates) => string;
	muted: boolean;
}

export const UPDATE_STATUS_VIEW: Record<Exclude<UpdateStatus, 'available'>, StatusView> = {
	[UpdateStatus.CURRENT]: {
		check: () => 'ok',
		label: (update) => `${update.installed} is the latest release`,
		muted: false
	},
	[UpdateStatus.UNCHECKED]: {
		check: (update) => (update.error ? 'failed' : 'untested'),
		label: () => 'Not checked',
		muted: true
	},
	[UpdateStatus.OFF]: { check: () => 'off', label: () => 'Off', muted: true },
	[UpdateStatus.UNSUPPORTED]: {
		check: () => 'untested',
		label: () => 'Not a release build',
		muted: true
	}
};
