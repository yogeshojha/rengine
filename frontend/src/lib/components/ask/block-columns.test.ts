import { describe, expect, it } from 'vitest';
import {
	BLOCK_COLUMNS,
	aboutRow,
	blockHref,
	groupQuery,
	rankValue,
	rowHref,
	rowLabel
} from './block-columns';
import { RankKind, SortOrder } from '$lib/config/ask';
import type { BlockRank } from '$lib/types/ask';
import { MAX_QUERY_LENGTH, SurfaceDimension } from '$lib/config/surface';

describe('block links', () => {
	it('opens the dimension page with the block query', () => {
		const href = blockHref('web_assets', 'tech:wordpress', null);
		expect(href).toBe('/surface/web-assets?q=tech%3Awordpress');
	});

	it('narrows to the thread scope when it is filtered', () => {
		const href = blockHref('vulnerabilities', 'is:kev', ['a.com', 'b.com']) ?? '';
		const params = new URL(href, 'http://x').searchParams;
		expect(params.get('vuln_q')).toBe('target=[a.com,b.com] and (is:kev)');
		expect(params.get('vuln_view')).toBe('findings');
	});

	it('draws no link for an empty scope or an over-long query', () => {
		expect(blockHref('web_assets', 'is:new', [])).toBeNull();
		expect(blockHref('web_assets', `tech:${'x'.repeat(MAX_QUERY_LENGTH)}`, null)).toBeNull();
		expect(blockHref('web_assets', 'is:new', [], 'scan-1')).toBeNull();
	});

	it('opens a scan thread on the scan tab without a target clause', () => {
		const href = blockHref('web_assets', 'is:new', ['a.com'], 'scan-1') ?? '';
		expect(href).toContain('/scans/scan-1');
		expect(href).not.toContain('target');
	});

	it('combines a group with its block query', () => {
		expect(groupQuery('tech:x or tech:y', 'status:200')).toBe('(tech:x or tech:y) and status:200');
		expect(groupQuery(null, 'status:200')).toBe('status:200');
	});

	it('opens a row in the scan that recorded it', () => {
		const href = rowHref('web_assets', { name: 'wiki.example.com', _scan_id: 's1' }) ?? '';
		expect(href).toContain('/scans/s1');
		expect(href).toContain('asset=wiki.example.com');
	});

	it('names a service with a bracketed IPv6 address', () => {
		const row = { ip: '2001:db8::1', port: 443 };
		expect(rowLabel('services', row)).toBe('[2001:db8::1]:443');
		expect(aboutRow('services', row)).toBe('services:[2001:db8::1]:443');
	});
});

describe('a ranked block', () => {
	const rank = (kind: string, order: string = SortOrder.DESC, fixed = false): BlockRank => ({
		label: 'exposure score',
		kind,
		order,
		fixed,
		line: ''
	});

	it('prints the value that ranks a row', () => {
		expect(rankValue(rank(RankKind.NUMBER), { _ranked: 12345 })).toBe('12,345');
		expect(rankValue(rank(RankKind.NUMBER), { _ranked: 9.84 })).toBe('9.8');
		expect(rankValue(rank(RankKind.PERCENT), { _ranked: 0.97939 })).toBe('97.9%');
		expect(rankValue(rank(RankKind.BYTES), { _ranked: 0 })).not.toBe('');
		expect(rankValue(rank(RankKind.NUMBER), { name: 'a.example.com' })).toBe('');
	});
});

describe('a list cell', () => {
	it('counts the values it leaves out', () => {
		const ports = BLOCK_COLUMNS[SurfaceDimension.IPS].find((c) => c.key === 'ports');
		expect(ports?.cell({ ports: [21, 22, 80, 143, 443, 8080, 8443] })).toEqual({
			kind: 'list',
			items: ['21', '22', '80', '143', '443'],
			rest: ['8080', '8443']
		});
		expect(ports?.cell({ ports: [80] })).toEqual({ kind: 'list', items: ['80'], rest: [] });
		expect(ports?.cell({ ports: [] })).toEqual({ kind: 'empty' });
	});
});
