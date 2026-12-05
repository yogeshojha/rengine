import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const SRC = join(import.meta.dirname, '..');
const TAG = /<EmptyState\b[^]*?(?:\/>|>\n|>$)/gm;
const CONTAINER = /class="[^"]*(?<![\w-])(?:border|bg-|rounded)[^"]*"/;

const rel = (file: string) => file.slice(SRC.length + 1);

describe('empty state', () => {
	it('draws its own container', () => {
		const offenders = sourceFiles(SRC, /\.svelte$/)
			.filter((file) => !file.endsWith('empty-state.svelte'))
			.flatMap((file) =>
				(readFileSync(file, 'utf8').match(TAG) ?? [])
					.filter((tag) => CONTAINER.test(tag))
					.map(() => rel(file))
			);
		expect(offenders).toEqual([]);
	});
});
