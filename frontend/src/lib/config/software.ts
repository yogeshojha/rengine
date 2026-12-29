export const nvdUrl = (cve: string) => `https://nvd.nist.gov/vuln/detail/${cve}`;

export enum Caveat {
	BACKPORT = 'backport',
	CONDITIONAL = 'conditional',
	FINGERPRINT = 'fingerprint',
	COARSE = 'coarse'
}

export const CAVEAT_HELP: Record<string, string> = {
	[Caveat.BACKPORT]:
		'Distribution build detected. Security fixes may retain the original version number.',
	[Caveat.CONDITIONAL]: 'NVD lists an additional component that was not identified on this asset.',
	[Caveat.FINGERPRINT]: 'The version was read from the page body.',
	[Caveat.COARSE]:
		'Only a major version was reported. The match covers every release in that series.'
};

export enum RangeSource {
	NVD = 'nvd',
	RECORD = 'record'
}

export const RANGE_SOURCE_HELP: Record<string, string> = {
	[RangeSource.NVD]: 'The affected versions NVD states for the CVE.',
	[RangeSource.RECORD]:
		"The affected versions the CVE's publisher states. NVD has not analysed this CVE."
};

export enum Confidence {
	HIGH = 'high',
	MEDIUM = 'medium',
	LOW = 'low'
}

export const CONFIDENCE_HELP: Record<string, string> = {
	[Confidence.HIGH]: 'The server stated the version and NVD names no further condition.',
	[Confidence.MEDIUM]: 'One part of the match is unverified.',
	[Confidence.LOW]: 'Two or more parts of the match are unverified.'
};

export const CONFIDENCE_VARIANT: Record<string, 'default' | 'secondary' | 'outline'> = {
	[Confidence.HIGH]: 'default',
	[Confidence.MEDIUM]: 'secondary',
	[Confidence.LOW]: 'outline'
};

export const CONFIDENCE_TEXT: Record<string, string> = {
	[Confidence.HIGH]: 'text-foreground',
	[Confidence.MEDIUM]: 'text-muted-foreground',
	[Confidence.LOW]: 'text-muted-foreground'
};
