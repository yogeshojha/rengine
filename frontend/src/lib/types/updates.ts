export interface Release {
	version: string;
	tag: string;
	published_at: string | null;
	url: string;
	notes: string;
	security: boolean;
}

export interface Updates {
	status: string;
	enabled: boolean;
	installed: string;
	latest: string | null;
	behind: number;
	security: boolean;
	releases: Release[];
	checked_at: string | null;
	error: string | null;
	install: string;
	command: string[];
	command_note: string | null;
	guide_url: string;
	releases_url: string;
}

export type AvailableUpdate = Updates & { latest: string };
