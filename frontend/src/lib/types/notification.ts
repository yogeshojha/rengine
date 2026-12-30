import { NEW_CHECKS_LABEL } from '$lib/config/new-checks';
import type { MessageLevel } from '$lib/types/message-level';

export const NOTIFICATION_TYPES = [
	'scan',
	'system',
	'security',
	'vulnerability',
	'target',
	'resource',
	'integration',
	'watch',
	'new_checks',
	'tripwire'
] as const;

export type NotificationType = (typeof NOTIFICATION_TYPES)[number];

export const NOTIFICATION_TYPE_LABELS: Record<NotificationType, string> = {
	scan: 'Scan',
	system: 'System',
	security: 'Security',
	vulnerability: 'Vulnerability',
	target: 'Target',
	resource: 'Resource',
	integration: 'Programs',
	watch: 'Watch',
	new_checks: NEW_CHECKS_LABEL,
	tripwire: 'Tripwire'
};

export type NotificationSeverity = MessageLevel;

export interface NotificationMetadata {
	url?: string;
	scan_id?: string;
	target_id?: string;
}

export interface Notification {
	id: string;
	project_id?: string | null;
	type: NotificationType;
	severity: NotificationSeverity;
	title: string;
	message: string;
	notification_metadata: NotificationMetadata;
	is_read: boolean;
	created_at: string;
	expires_at: string;
}

export interface NotificationStats {
	total: number;
	unread: number;
}
