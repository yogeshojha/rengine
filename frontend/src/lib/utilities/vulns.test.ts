import { describe, expect, it } from 'vitest';
import { Scanner } from '$lib/config/vulnerabilities';
import {
	emptyVulnQuery,
	findingTypeLabel,
	otherAssetsLabel,
	relatedLine,
	rescanSeed,
	vulnQueryChips
} from './vulns';

const finding = (matched_at: string, host: string | null, ip: string | null = null) => ({
	matched_at,
	host,
	ip
});

describe('finding type labels', () => {
	it('uses template only for a Nuclei filter', () => {
		expect(findingTypeLabel([])).toBe('Finding type');
		expect(findingTypeLabel([Scanner.NUCLEI, Scanner.RENGINE])).toBe('Finding type');
		expect(findingTypeLabel([Scanner.RENGINE])).toBe('Finding type');
		expect(findingTypeLabel([Scanner.NUCLEI])).toBe('Template');
	});

	it('retains the template ID in the filter chip', () => {
		const query = { ...emptyVulnQuery(), templates: ['example'] };
		expect(vulnQueryChips(query)[0].label).toBe('Finding type · example');
		query.scanners = [Scanner.NUCLEI];
		expect(vulnQueryChips(query)[0].label).toBe('Template · example');
	});
});

describe('rescanSeed', () => {
	it('keeps a non-default port', () => {
		const seed = rescanSeed(finding('http://172.29.0.13:3000/rest/products?q=1', '172.29.0.13'));
		expect(seed).toBe('http://172.29.0.13:3000');
	});

	it('drops a default port', () => {
		const seed = rescanSeed(finding('https://a.example.com:443/login', 'a.example.com'));
		expect(seed).toBe('https://a.example.com');
	});

	it('reads the host or address off HTTP', () => {
		expect(rescanSeed(finding('a.example.com:22', 'a.example.com'))).toBe('a.example.com');
		expect(rescanSeed(finding('10.0.0.1:53', null, '10.0.0.1'))).toBe('10.0.0.1');
	});
});

describe('relatedLine', () => {
	it('distinguishes a template from other finding types', () => {
		expect(otherAssetsLabel(1, Scanner.NUCLEI)).toBe('Same template on 1 other asset');
		expect(otherAssetsLabel(2, Scanner.RENGINE)).toBe('Same finding type on 2 other assets');
		expect(otherAssetsLabel(1, Scanner.MANUAL)).toBe('Same finding type on 1 other asset');
	});

	it('counts the findings on the web asset and other assets with the same template', () => {
		expect(relatedLine(3, 0, 0, 'web asset', Scanner.NUCLEI)).toBe('3 on this web asset');
		expect(relatedLine(3, 4, 0, 'web asset', Scanner.NUCLEI)).toBe(
			'3 on this web asset · same template on 4 other assets'
		);
	});

	it('states the replays beside the related asset count', () => {
		expect(relatedLine(3, 4, 2, 'web asset', Scanner.NUCLEI)).toBe(
			'3 on this web asset · same template on 4 other assets · reproduced on 2 equivalent'
		);
		expect(relatedLine(1, 4, 2, 'web asset', Scanner.NUCLEI)).toBe(
			'Same template on 4 other assets · reproduced on 2 equivalent'
		);
	});

	it('is empty with one finding on the web asset and no replay', () => {
		expect(relatedLine(1, 4, 0, 'web asset', Scanner.NUCLEI)).toBe('');
		expect(relatedLine(0, 0, 0, 'web asset', Scanner.NUCLEI)).toBe('');
	});

	it('states a replay with no other web asset of the check', () => {
		expect(relatedLine(1, 0, 1, 'web asset', Scanner.NUCLEI)).toBe('Reproduced on 1 equivalent');
		expect(relatedLine(0, 0, 2, 'web asset', Scanner.NUCLEI)).toBe('Reproduced on 2 equivalent');
		expect(relatedLine(2, 0, 1, 'web asset', Scanner.NUCLEI)).toBe(
			'2 on this web asset · reproduced on 1 equivalent'
		);
	});
});
