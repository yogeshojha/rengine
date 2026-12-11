import { describe, expect, it } from 'vitest';
import type { Recheck, RecheckChange } from '$lib/types/recheck';
import { realChanges, recheckLabel, runStarted, seedKey } from './rechecks';

describe('seedKey', () => {
	it('keys a URL seed by its address', () => {
		expect(seedKey({ kind: 'url', value: 'http://172.29.0.13:3000' })).toEqual([
			'address',
			'172.29.0.13'
		]);
		expect(seedKey({ kind: 'url', value: 'http://[2001:db8::1]:8080' })).toEqual([
			'address',
			'2001:db8::1'
		]);
	});

	it('keys a URL seed by its host', () => {
		expect(seedKey({ kind: 'url', value: 'https://App.Example.com:8443' })).toEqual([
			'host',
			'app.example.com'
		]);
	});

	it('keeps host and address seeds', () => {
		expect(seedKey({ kind: 'host', value: 'a.example.com' })).toEqual(['host', 'a.example.com']);
		expect(seedKey({ kind: 'address', value: '10.0.0.1' })).toEqual(['address', '10.0.0.1']);
	});

	it('drops what cannot be keyed', () => {
		expect(seedKey({ kind: 'url', value: 'http://[2001:db8::1' })).toBeNull();
		expect(seedKey({ kind: 'host', value: ' ' })).toBeNull();
	});
});

const TITLE: RecheckChange = {
	field: 'title',
	label: 'Title',
	before: 'Old',
	after: 'New',
	tone: 'neutral'
};
const UNTESTED: RecheckChange = {
	field: 'findings',
	label: 'Findings',
	before: null,
	after: '2 not tested',
	tone: 'neutral',
	untested: true
};

function recheck(changes: RecheckChange[], changed: boolean): Recheck {
	return {
		id: 'r',
		scan_id: 's',
		parent_scan_id: 'p',
		dimension: 'web_assets',
		asset_kind: 'host',
		asset_key: 'a.example.com',
		changed,
		changes,
		created_at: '2026-11-23T00:00:00Z',
		status: 'completed',
		stage_titles: [],
		duration_seconds: null
	};
}

describe('realChanges', () => {
	it('leaves out findings that were not tested', () => {
		expect(realChanges(recheck([TITLE, UNTESTED], true))).toEqual([TITLE]);
	});

	it('labels a recheck by its real changes', () => {
		expect(recheckLabel(recheck([TITLE, UNTESTED], true))).toBe('title Old → New');
		expect(recheckLabel(recheck([UNTESTED], false))).toBe('unchanged');
	});
});

describe('runStarted', () => {
	it('names the rechecked assets with the noun the server sent', () => {
		const run = {
			run_group_id: 'g',
			scans: [],
			noun: 'web asset',
			noun_plural: 'web assets',
			asset_count: 1,
			matched: 2,
			target_count: 1,
			capped: false,
			stage_titles: []
		};
		expect(runStarted(run)).toBe('Rechecking 1 web asset');
	});
});
