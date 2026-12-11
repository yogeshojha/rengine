import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const read = (name: string) => readFileSync(join(import.meta.dirname, name), 'utf8');
const source = read('users-panel.svelte');
const access = read('project-access-dialog.svelte');
const keys = read('user-access-keys-dialog.svelte');

describe('users panel', () => {
	it('opens the access keys of a user from the row menu', () => {
		expect(source).toMatch(/<DropdownMenu\.Item onSelect=\{\(\) => \(viewingKeys = user\)\}>/);
		expect(source).toContain('<UserAccessKeysDialog user={viewingKeys}');
	});

	it('shows the stored grant in a Features column after Projects', () => {
		const head = source.indexOf('role="columnheader">Features</div>');
		expect(head).toBeGreaterThan(source.indexOf('role="columnheader">Projects</div>'));
		expect(source).toContain('featureGrant(user, offered)');
	});

	it('grants features to a standard user alone on create', () => {
		expect(source).toContain('...(role === ADMIN ? {} : { features })');
		expect(source).toContain('{EVERY_FEATURE_HELD}');
		expect(source).toContain('<FeatureChecklist {offered} bind:selected={features}');
	});
});

describe('access dialog', () => {
	it('saves projects with PUT and creation and features with one PATCH', () => {
		expect(access).toContain('usersApi.setProjects(user.id');
		expect(access).toContain('patch.features = features');
		expect(access).toContain('usersApi.update(user.id, patch)');
	});
});

describe('user access keys dialog', () => {
	it('states that the keys are refused without API access', () => {
		expect(keys).toContain('!grants(user, Feature.API_ACCESS)');
		expect(keys).toContain('keysRefused(user.username)');
	});
});
