import { describe, expect, it } from 'vitest';
import { InstanceMode } from './capabilities';
import {
	accessSummary,
	countOffered,
	DEFAULT_FEATURES,
	Feature,
	featureGrant,
	featureLabels,
	grantLabel,
	grants,
	keysRefused,
	notGrantedTo,
	offeredFeatures,
	REMOTE_CONTROL_NOT_GRANTED,
	sameFeatures,
	withOffered
} from './features';

const bounty = offeredFeatures(InstanceMode.BugBounty);
const corporate = offeredFeatures(InstanceMode.Corporate);
const every = bounty.map((f) => f.key);

describe('accessSummary', () => {
	it('counts projects and features and names the user', () => {
		expect(accessSummary(3, 5, 11, 15, 'alice')).toBe(
			'3 of 5 projects, 11 of 15 features. Open sessions of alice are signed out on save.'
		);
	});

	it('leaves projects out when the instance has none', () => {
		expect(accessSummary(0, 0, 12, 14, 'priya.n')).toBe(
			'12 of 14 features. Open sessions of priya.n are signed out on save.'
		);
	});
});

describe('featureGrant', () => {
	it('reads All for an administrator whatever is stored', () => {
		expect(featureGrant({ is_superuser: true, features: [] }, bounty)).toEqual({ kind: 'all' });
	});

	it('reads All for a standard user holding every offered feature', () => {
		expect(featureGrant({ is_superuser: false, features: every }, bounty)).toEqual({
			kind: 'all'
		});
		const noBounty = every.filter((k) => k !== Feature.BOUNTY_HUB);
		expect(featureGrant({ is_superuser: false, features: noBounty }, corporate)).toEqual({
			kind: 'all'
		});
	});

	it('counts a partial grant against the offered features alone', () => {
		const grant = featureGrant({ is_superuser: false, features: [...DEFAULT_FEATURES] }, bounty);
		expect(grant).toEqual({ kind: 'some', held: 12, total: 15 });
		expect(grantLabel(grant)).toBe('12 of 15');
		const held = [Feature.SCANS, Feature.BOUNTY_HUB];
		const partial = featureGrant({ is_superuser: false, features: held }, corporate);
		expect(grantLabel(partial)).toBe('1 of 14');
	});

	it('reads None when nothing offered is granted', () => {
		const grant = featureGrant({ is_superuser: false, features: [Feature.BOUNTY_HUB] }, corporate);
		expect(grant).toEqual({ kind: 'none' });
		expect(grantLabel(grant)).toBe('None');
		expect(grantLabel(featureGrant({ is_superuser: false }, bounty))).toBe('None');
	});
});

describe('withOffered', () => {
	it('keeps a stored feature the mode does not offer', () => {
		const selected = [Feature.SCANS, Feature.BOUNTY_HUB];
		expect(withOffered(selected, corporate, [])).toEqual([Feature.BOUNTY_HUB]);
		expect(withOffered(selected, corporate, [...DEFAULT_FEATURES])).toEqual([
			...DEFAULT_FEATURES.slice(0, 11),
			Feature.BOUNTY_HUB,
			Feature.API_ACCESS
		]);
	});

	it('selects every offered feature in display order', () => {
		expect(withOffered([], bounty, every)).toEqual(every);
	});

	it('counts the offered part of a selection', () => {
		expect(countOffered([Feature.SCANS, Feature.BOUNTY_HUB], corporate)).toBe(1);
		expect(countOffered([Feature.SCANS, Feature.BOUNTY_HUB], bounty)).toBe(2);
	});
});

describe('sameFeatures', () => {
	it('ignores order, repeats and unknown keys', () => {
		const stored = ['scans', 'toolbox', 'later'];
		expect(sameFeatures([Feature.TOOLBOX, Feature.SCANS], stored)).toBe(true);
		expect(sameFeatures([Feature.SCANS], [Feature.SCANS, Feature.AI])).toBe(false);
	});
});

describe('copy', () => {
	it('names the subject of a refusal', () => {
		expect(notGrantedTo('Scanning', 'alice')).toBe('Scanning is not granted to alice.');
		expect(keysRefused('alice')).toBe(
			'API access is not granted to alice. API access keys cannot be used.'
		);
		expect(REMOTE_CONTROL_NOT_GRANTED).toBe('Remote control not granted');
	});

	it('lists held labels in display order', () => {
		expect(featureLabels([Feature.API_ACCESS, Feature.SCANS])).toEqual(['Scanning', 'API access']);
		expect(featureLabels(null)).toEqual([]);
	});

	it('reads a grant from the stored features', () => {
		const keys = [Feature.API_ACCESS];
		expect(grants({ is_superuser: true, features: [] }, Feature.API_ACCESS)).toBe(true);
		expect(grants({ is_superuser: false, features: keys }, Feature.API_ACCESS)).toBe(true);
		expect(grants({ is_superuser: false, features: [] }, Feature.API_ACCESS)).toBe(false);
	});
});
