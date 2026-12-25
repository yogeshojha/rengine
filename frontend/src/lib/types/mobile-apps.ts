import type { Build, Grant, Platform } from '$lib/config/mobile-apps';

export interface MobileAppsSummary {
	checked_at: string;
	hosts_checked: number;
	hosts_failed: number;
	total: number;
	ios: number;
	android: number;
	not_production: number;
	new: number;
}

export interface MobileApp {
	platform: Platform;
	identifier: string;
	app_id: string;
	team_id: string | null;
	build: Build;
	fingerprints: number;
	hosts: string[];
	grants: Grant[];
	name: string | null;
	seller: string | null;
	store_url: string | null;
	first_seen: string;
	is_new: boolean;
}

export interface ChangedApp {
	platform: Platform;
	identifier: string;
	app_id: string;
	team_id: string | null;
	build: Build;
	hosts: string[];
}

export interface MobileAppChange {
	id: string;
	scan_id: string | null;
	checked_at: string;
	previous_checked_at: string | null;
	apps_from: number;
	apps_to: number;
	added: ChangedApp[];
	removed: ChangedApp[];
}

export interface MobileAppsReport extends MobileAppsSummary {
	first_checked_at: string;
	hosts: string[];
	declaring_hosts: number;
	apps: MobileApp[];
	changes: MobileAppChange[];
}
