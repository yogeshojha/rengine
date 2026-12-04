import { describe, expect, it } from 'vitest';
import { seedKey } from './rechecks';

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
