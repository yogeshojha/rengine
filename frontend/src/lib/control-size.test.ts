import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const SRC = join(import.meta.dirname, '..');
const APP_ROUTES = join(SRC, 'routes', '(app)');
const COMPONENTS = join(SRC, 'lib', 'components');
const TOOLBARS = [
	'arsenal/nuclei-library.svelte',
	'arsenal/wordlist-library.svelte',
	'bounty-hub/filter-bar.svelte',
	'connectors/queue-panel.svelte',
	'dashboard/scope-bar.svelte',
	'engines/engine-summary-bar.svelte',
	'reports/library-toolbar.svelte',
	'scans/results/correlation/correlation-tab.svelte',
	'scans/results/table/filter-toolbar.svelte',
	'scans/results/table/scans-window.svelte',
	'scans/results/table/view-controls.svelte',
	'scans/results/table/view-toggle.svelte',
	'settings/instance-settings-panel.svelte',
	'targets/page-size-selector.svelte',
	'targets/target-filters.svelte'
].map((name) => join(COMPONENTS, name));

const rel = (file: string) => file.slice(SRC.length + 1);

function openingTags(source: string, name: string): string[] {
	const tags: string[] = [];
	let from = source.indexOf(`<${name}`);
	while (from !== -1) {
		let depth = 0;
		let end = from;
		for (; end < source.length; end += 1) {
			const c = source[end];
			if (c === '{') depth += 1;
			else if (c === '}') depth -= 1;
			else if (c === '>' && depth === 0) break;
		}
		tags.push(source.slice(from, end + 1));
		from = source.indexOf(`<${name}`, end);
	}
	return tags;
}

function offSize(file: string): string[] {
	const source = readFileSync(file, 'utf8');
	const found: string[] = [];
	for (const tag of openingTags(source, 'Select.Trigger'))
		if (!tag.includes('size="sm"')) found.push('Select.Trigger');
	for (const tag of openingTags(source, 'InputGroup.Root'))
		if (!/\bh-[78]\b/.test(tag)) found.push('InputGroup.Root');
	for (const tag of openingTags(source, 'ToggleGroup.Root'))
		if (/size="lg"/.test(tag)) found.push('ToggleGroup.Root');
	return found.map((control) => `${rel(file)}: ${control}`);
}

describe('control size', () => {
	it('keeps route toolbars at 32px', () => {
		const offenders = sourceFiles(APP_ROUTES, /\+page\.svelte$/).flatMap(offSize);
		expect(offenders).toEqual([]);
	});

	it('keeps shared toolbars at 32px', () => {
		const offenders = TOOLBARS.flatMap((file) => [
			...offSize(file),
			...openingTags(readFileSync(file, 'utf8'), 'ToggleGroup.Root')
				.filter((tag) => tag.includes('size="sm"'))
				.map(() => `${rel(file)}: ToggleGroup.Root`)
		]);
		expect(offenders).toEqual([]);
	});
});
