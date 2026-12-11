import { describe, expect, it } from 'vitest';
import { InstanceMode } from './capabilities';
import {
	DEFAULT_FEATURES,
	FEATURE_GROUPS,
	FEATURES,
	Feature,
	featureLabel,
	holdsFeature,
	normalizeFeatures,
	notGranted,
	offeredFeatures
} from './features';

describe('features', () => {
	it('lists every feature once, in a known group', () => {
		expect(FEATURES.map((f) => f.key).sort()).toEqual(Object.values(Feature).sort());
		const groups = new Set(FEATURE_GROUPS.map((g) => g.key));
		for (const spec of FEATURES) expect(groups.has(spec.group)).toBe(true);
	});

	it('grants everything but AI, Bounty Hub and Remote control by default', () => {
		const off = FEATURES.filter((f) => !DEFAULT_FEATURES.includes(f.key)).map((f) => f.key);
		expect(off).toEqual([Feature.AI, Feature.BOUNTY_HUB, Feature.REMOTE_CONTROL]);
	});

	it('offers Bounty Hub in bug bounty mode alone', () => {
		const bounty = offeredFeatures(InstanceMode.BugBounty).map((f) => f.key);
		const corporate = offeredFeatures(InstanceMode.Corporate).map((f) => f.key);
		expect(bounty).toHaveLength(15);
		expect(corporate).toHaveLength(14);
		expect(corporate).not.toContain(Feature.BOUNTY_HUB);
	});

	it('drops unknown keys and keeps display order', () => {
		expect(normalizeFeatures(['toolbox', 'later', 'scans', 'scans'])).toEqual([
			Feature.SCANS,
			Feature.TOOLBOX
		]);
		expect(normalizeFeatures(null)).toEqual([]);
	});

	it('reads the effective features of the signed-in account', () => {
		const user = { effective_features: [Feature.SCANS] };
		expect(holdsFeature(user, Feature.SCANS)).toBe(true);
		expect(holdsFeature(user, Feature.AI)).toBe(false);
		expect(holdsFeature(null, Feature.SCANS)).toBe(false);
		expect(holdsFeature({}, Feature.SCANS)).toBe(false);
	});

	it('words a refusal from the label', () => {
		expect(notGranted(featureLabel(Feature.SCANS))).toBe(
			'Scanning is not granted to this account.'
		);
	});
});
