import { describe, expect, it } from 'vitest';
import { parse, withEngineDetails } from './engine-yaml';

const suggestion = { name: 'Web inventory', description: 'Review web assets.' };

describe('Ask engine details', () => {
	it('updates only the two descriptive fields and preserves comments', () => {
		const source = '# header\nname: Old # note\ndescription: Old details\nstages: {}\n';
		const updated = withEngineDetails(source, suggestion);
		expect(updated).toContain('# header');
		expect(updated).toContain('# note');
		expect(parse(updated!).toJS()).toEqual({ ...suggestion, stages: {} });
	});

	it('treats text as scalar data when the description is absent', () => {
		const source = 'name: Old\nstages: {}\n';
		const details = { ...suggestion, description: 'Notes:\nextra: value' };
		expect(parse(withEngineDetails(source, details)!).toJS()).toEqual({ ...details, stages: {} });
	});

	it.each([
		'name: [',
		'name: &n Old\nother: *n',
		'name: old\nname: duplicate',
		'name: [old]',
		'[]'
	])('rejects unsafe or malformed fields in %s', (source) => {
		expect(withEngineDetails(source, suggestion)).toBeNull();
	});
});
