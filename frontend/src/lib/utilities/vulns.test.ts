import { describe, expect, it } from 'vitest';
import { rescanSeed } from './vulns';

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
