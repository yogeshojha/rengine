import { describe, expect, it, vi } from 'vitest';
import { FEATURES_GRANTED_BY, Feature, WATCH_FEATURES, notGranted } from '$lib/config/features';
import {
	deniedPage,
	holdsAll,
	holdsAny,
	isFeatureRefusal,
	refusalFor,
	refusalReload
} from './feature-access';

const reader = { effective_features: [Feature.TOOLBOX] };
const scanner = { effective_features: [Feature.SCANS, Feature.TARGETS] };

describe('refusalFor', () => {
	it('is null when every feature is held', () => {
		expect(refusalFor(scanner, Feature.SCANS)).toBeNull();
		expect(refusalFor(scanner, [Feature.SCANS, Feature.TARGETS])).toBeNull();
	});

	it('names the first feature the account lacks', () => {
		expect(refusalFor(reader, Feature.SCANS)).toBe('Scanning is not granted to this account.');
		expect(refusalFor(scanner, [Feature.SCANS, Feature.AI, Feature.DELETE])).toBe(
			'AI is not granted to this account.'
		);
	});

	it('refuses everything while no account is loaded', () => {
		expect(refusalFor(null, Feature.TOOLBOX)).toBe(notGranted('Toolbox'));
		expect(refusalFor({}, Feature.TOOLBOX)).toBe(notGranted('Toolbox'));
	});
});

describe('holdsAll and holdsAny', () => {
	it('reads the effective features', () => {
		expect(holdsAll(scanner, [Feature.SCANS, Feature.TARGETS])).toBe(true);
		expect(holdsAll(scanner, [Feature.SCANS, Feature.DELETE])).toBe(false);
		expect(holdsAny(reader, [Feature.SCANS, Feature.DELETE])).toBe(false);
		expect(holdsAny(scanner, [Feature.DELETE, Feature.TARGETS])).toBe(true);
		expect(holdsAny(scanner, [])).toBe(false);
	});
});

describe('deniedPage', () => {
	it('titles the page with the refusal', () => {
		expect(deniedPage(reader, Feature.AI)).toEqual({
			title: 'AI is not granted to this account.',
			description: FEATURES_GRANTED_BY
		});
		expect(FEATURES_GRANTED_BY).toBe('An administrator grants features.');
	});

	it('is null for a holder', () => {
		expect(deniedPage(reader, Feature.TOOLBOX)).toBeNull();
	});
});

describe('isFeatureRefusal', () => {
	it('matches a 403 the feature gate wrote', () => {
		expect(isFeatureRefusal(403, notGranted('Bounty Hub'))).toBe(true);
	});

	it('leaves every other answer alone', () => {
		expect(isFeatureRefusal(404, notGranted('Bounty Hub'))).toBe(false);
		expect(isFeatureRefusal(403, 'Access key is read-only.')).toBe(false);
		expect(isFeatureRefusal(403, 'API access is not granted to alice.')).toBe(false);
		expect(isFeatureRefusal(403, notGranted(''))).toBe(false);
	});
});

describe('refusalReload', () => {
	it('reloads once per refusal until reset', async () => {
		const reload = vi.fn(() => Promise.resolve());
		const gate = refusalReload(reload);
		await gate.refused(notGranted('Scanning'));
		expect(gate.refused(notGranted('Scanning'))).toBeNull();
		expect(reload).toHaveBeenCalledTimes(1);
		await gate.refused(notGranted('Deletion'));
		expect(reload).toHaveBeenCalledTimes(2);
		gate.reset();
		await gate.refused(notGranted('Scanning'));
		expect(reload).toHaveBeenCalledTimes(3);
	});

	it('shares one reload between refusals that arrive together', async () => {
		let release = () => {};
		const reload = vi.fn(
			() =>
				new Promise<void>((done) => {
					release = () => done();
				})
		);
		const gate = refusalReload(reload);
		const first = gate.refused(notGranted('Scanning'));
		const second = gate.refused(notGranted('Triage'));
		expect(second).toBe(first);
		release();
		await first;
		expect(reload).toHaveBeenCalledTimes(1);
	});
});

describe('WATCH_FEATURES', () => {
	it('needs Scanning and Target editing', () => {
		expect(refusalFor(scanner, WATCH_FEATURES)).toBeNull();
		expect(refusalFor({ effective_features: [Feature.TARGETS] }, WATCH_FEATURES)).toBe(
			notGranted('Scanning')
		);
		expect(refusalFor({ effective_features: [Feature.SCANS] }, WATCH_FEATURES)).toBe(
			notGranted('Target editing')
		);
	});
});
