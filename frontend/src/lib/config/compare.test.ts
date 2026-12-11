import { describe, expect, it } from 'vitest';
import { ChangeSignal, SIGNAL, signalSpec } from './compare';
import { SurfaceDimension } from './surface';

const FINDING_SIGNALS = [
	ChangeSignal.KEV_APPEARED,
	ChangeSignal.CRITICAL_APPEARED,
	ChangeSignal.FINDING_APPEARED,
	ChangeSignal.FINDING_GONE
];

describe('signalSpec', () => {
	it('labels every signal', () => {
		for (const key of Object.values(ChangeSignal)) expect(SIGNAL[key]?.label).toBeTruthy();
	});

	it('keeps the finding wording on a finding row', () => {
		for (const key of FINDING_SIGNALS) {
			expect(signalSpec(key, SurfaceDimension.VULNERABILITIES)).toBe(SIGNAL[key]);
		}
	});

	it('names a software CVE on a software row', () => {
		for (const key of FINDING_SIGNALS) {
			const spec = signalSpec(key, SurfaceDimension.SOFTWARE);
			expect(spec.label).toMatch(/software CVE/i);
			expect(spec.label).not.toMatch(/finding/i);
			expect(spec.icon).toBe(SIGNAL[key].icon);
			expect(spec.tone).toBe(SIGNAL[key].tone);
		}
	});

	it('leaves the other software signals as they are', () => {
		expect(signalSpec(ChangeSignal.SEVERITY_RAISED, SurfaceDimension.SOFTWARE)).toBe(
			SIGNAL[ChangeSignal.SEVERITY_RAISED]
		);
	});

	it('names a secret on a secrets row', () => {
		const spec = signalSpec(ChangeSignal.FINDING_APPEARED, SurfaceDimension.SECRETS);
		expect(spec.label).toBe('New secret');
		expect(spec.icon).toBe(SIGNAL[ChangeSignal.FINDING_APPEARED].icon);
		expect(spec.tone).toBe(SIGNAL[ChangeSignal.FINDING_APPEARED].tone);
		expect(signalSpec(ChangeSignal.ASSET_GONE, SurfaceDimension.SECRETS)).toBe(
			SIGNAL[ChangeSignal.ASSET_GONE]
		);
	});

	it('names a public identifier that appeared on a secrets row', () => {
		const spec = signalSpec(ChangeSignal.IDENTIFIER_APPEARED, SurfaceDimension.SECRETS);
		expect(spec).toBe(SIGNAL[ChangeSignal.IDENTIFIER_APPEARED]);
		expect(spec.label).toBe('New public identifier');
		expect(spec.tone).toBe(SIGNAL[ChangeSignal.ENDPOINT_APPEARED].tone);
	});

	it('reads an unknown signal as a details change', () => {
		expect(signalSpec('unknown')).toBe(SIGNAL[ChangeSignal.ATTRIBUTES_CHANGED]);
	});
});
