import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const ROOT = join(import.meta.dirname, '..');
const FAINT_TEXT = /\btext-muted-foreground\/\d+/g;

const rel = (file: string) => file.slice(ROOT.length + 1);

describe('text contrast', () => {
	it('draws muted text at full strength', () => {
		const offenders = sourceFiles(ROOT, /\.(svelte|ts)$/)
			.filter((file) => !file.endsWith('.test.ts'))
			.map((file) => ({ file, hits: readFileSync(file, 'utf8').match(FAINT_TEXT) }))
			.filter((entry) => entry.hits)
			.map((entry) => `${rel(entry.file)}: ${entry.hits?.join(' ')}`);
		expect(offenders).toEqual([]);
	});
});
