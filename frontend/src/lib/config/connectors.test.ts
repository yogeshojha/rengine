import { describe, expect, it } from 'vitest';
import { isOutdated } from './connectors';

const SHIPPED = 'rengine-connector-0.9.0.jar';

describe('isOutdated', () => {
	it('flags an extension older than the shipped jar', () => {
		expect(isOutdated('burp-connector/0.8.3', SHIPPED)).toBe(true);
		expect(isOutdated('burp-connector/0.9.0', 'rengine-connector-0.10.0.jar')).toBe(true);
	});

	it('accepts the shipped version', () => {
		expect(isOutdated('burp-connector/0.9.0', SHIPPED)).toBe(false);
	});

	it('accepts an extension newer than the shipped jar', () => {
		expect(isOutdated('burp-connector/3.0.0', SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector/0.10.0', SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector/0.9.1', SHIPPED)).toBe(false);
	});

	it('accepts an unknown version', () => {
		expect(isOutdated(null, SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector', SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector/0.8.3', null)).toBe(false);
		expect(isOutdated('burp-connector/0.8', SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector/harness', SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector/0.8.3', 'rengine-connector.jar')).toBe(false);
	});

	it('compares a pre-release by its numbers', () => {
		expect(isOutdated('burp-connector/0.8.3-rc1', SHIPPED)).toBe(true);
		expect(isOutdated('burp-connector/1.0.0-rc1', SHIPPED)).toBe(false);
		expect(isOutdated('burp-connector/0.9.0', 'rengine-connector-0.9.0-rc1.jar')).toBe(false);
	});
});
