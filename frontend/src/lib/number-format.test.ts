import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const ROOT = join(import.meta.dirname, '..');
const BROWSER_LOCALE =
	/\.toLocale(?:String|DateString|TimeString)\(\s*(?:\)|undefined)|Intl\.(?:NumberFormat|DateTimeFormat)\(\s*(?:\)(?!\.resolvedOptions)|undefined)/g;

const rel = (file: string) => file.slice(ROOT.length + 1);

describe('number and date format', () => {
	it('names a locale, never the browser default', () => {
		const offenders = sourceFiles(ROOT, /\.(svelte|ts)$/)
			.filter((file) => !file.endsWith('.test.ts'))
			.map((file) => ({ file, hits: readFileSync(file, 'utf8').match(BROWSER_LOCALE) }))
			.filter((entry) => entry.hits)
			.map((entry) => `${rel(entry.file)}: ${entry.hits?.join(' ')}`);
		expect(offenders).toEqual([]);
	});
});
