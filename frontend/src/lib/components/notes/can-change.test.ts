import { describe, expect, it } from 'vitest';
import { Feature } from '$lib/config/features';
import { canChangeNote } from './subject';

describe('canChangeNote', () => {
	const note = { created_by: 'author' };
	const triage = [Feature.TRIAGE];

	it('lets the author and an administrator edit', () => {
		expect(
			canChangeNote(note, { id: 'author', is_superuser: false, effective_features: triage })
		).toBe(true);
		expect(
			canChangeNote(note, { id: 'admin', is_superuser: true, effective_features: triage })
		).toBe(true);
	});

	it('keeps another member out', () => {
		expect(
			canChangeNote(note, { id: 'member', is_superuser: false, effective_features: triage })
		).toBe(false);
		expect(canChangeNote(note, null)).toBe(false);
	});

	it('keeps the author out without Triage', () => {
		expect(canChangeNote(note, { id: 'author', is_superuser: false, effective_features: [] })).toBe(
			false
		);
	});
});
