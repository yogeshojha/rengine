import { describe, expect, it } from 'vitest';
import { relatedLine, rescanSeed } from './vulns';

const finding = (matched_at: string, host: string | null, ip: string | null = null) => ({
	matched_at,
	host,
	ip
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
	it('counts the findings on the web asset and the other web assets of the check', () => {
		expect(relatedLine(3, 0, 0, 'web asset')).toBe('3 on this web asset');
		expect(relatedLine(3, 4, 0, 'web asset')).toBe('3 on this web asset · same check on 4 more');
	});

	it('states the replays beside the same-check count', () => {
		expect(relatedLine(3, 4, 2, 'web asset')).toBe(
			'3 on this web asset · same check on 4 more · reproduced on 2 equivalent'
		);
		expect(relatedLine(1, 4, 2, 'web asset')).toBe(
			'Same check on 4 more · reproduced on 2 equivalent'
		);
	});

	it('is empty with one finding on the web asset and no replay', () => {
		expect(relatedLine(1, 4, 0, 'web asset')).toBe('');
		expect(relatedLine(0, 0, 0, 'web asset')).toBe('');
	});

	it('states a replay with no other web asset of the check', () => {
		expect(relatedLine(1, 0, 1, 'web asset')).toBe('Reproduced on 1 equivalent');
		expect(relatedLine(0, 0, 2, 'web asset')).toBe('Reproduced on 2 equivalent');
		expect(relatedLine(2, 0, 1, 'web asset')).toBe(
			'2 on this web asset · reproduced on 1 equivalent'
		);
	});
});
