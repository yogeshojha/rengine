import Bug from '@lucide/svelte/icons/bug';
import Building2 from '@lucide/svelte/icons/building-2';
import FlaskConical from '@lucide/svelte/icons/flask-conical';
import PackageCheck from '@lucide/svelte/icons/package-check';
import type { BadgeVariant } from '$lib/components/ui/badge';
import type { IconComponent } from '$lib/config/icons';

export const MOBILE_APPS_TAB = 'mobile-apps';
export const MOBILE_APPS_LABEL = 'Mobile apps';

export enum Platform {
	IOS = 'ios',
	ANDROID = 'android'
}

export const PLATFORM: Record<Platform, { label: string; store: string }> = {
	[Platform.IOS]: { label: 'iOS', store: 'App Store' },
	[Platform.ANDROID]: { label: 'Android', store: 'Google Play' }
};

export enum Build {
	PRODUCTION = 'production',
	PRERELEASE = 'prerelease',
	DEBUG = 'debug',
	INTERNAL = 'internal'
}

export const BUILD: Record<Build, { label: string; icon: IconComponent; variant: BadgeVariant }> = {
	[Build.PRODUCTION]: { label: 'Production', icon: PackageCheck, variant: 'outline' },
	[Build.PRERELEASE]: { label: 'Pre-release', icon: FlaskConical, variant: 'warning' },
	[Build.DEBUG]: { label: 'Debug', icon: Bug, variant: 'warning' },
	[Build.INTERNAL]: { label: 'Internal', icon: Building2, variant: 'warning' }
};

export enum Grant {
	LINKS = 'links',
	CREDENTIALS = 'credentials',
	APP_CLIP = 'app_clip',
	HANDOFF = 'handoff',
	ORIGIN = 'origin'
}

export const GRANT: Record<Grant, { label: string }> = {
	[Grant.LINKS]: { label: 'App links' },
	[Grant.CREDENTIALS]: { label: 'Shared credentials' },
	[Grant.APP_CLIP]: { label: 'App Clip' },
	[Grant.HANDOFF]: { label: 'Handoff' },
	[Grant.ORIGIN]: { label: 'Trusted Web Activity' }
};

export enum Source {
	APPLE = 'apple',
	GOOGLE = 'google'
}

export const SOURCE: Record<Source, { label: string }> = {
	[Source.APPLE]: { label: 'Apple association cache' },
	[Source.GOOGLE]: { label: 'Google Digital Asset Links' }
};

export const SOURCE_NAMES = Object.values(SOURCE)
	.map((s) => s.label)
	.join(' and ');
