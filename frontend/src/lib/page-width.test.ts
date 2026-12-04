import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const SRC = join(import.meta.dirname, '..');
const APP_ROUTES = join(SRC, 'routes', '(app)');
const COMPONENTS = join(SRC, 'lib', 'components');
const CENTRED = ['ask', 'onboarding'].map((name) => join(COMPONENTS, name));

const BLOCK = /<(?:div|section|main|article|form)\b[^>]*?class="([^"]*)"/g;
const ROOT = /\n<(?:div|section|main)\b[^>]*?class="([^"]*)"/;
const WIDE_CAP = /(?<![\w:-])max-w-(?:3xl|4xl|5xl|6xl|7xl|screen-\w+)\b/;
const ANY_CAP = /(?<![\w:-])(?:max-w-(?!none|full)[\w[\]().%-]+|mx-auto)\b/;
const ROUTE_FILE = /\+(?:page|layout)\.svelte$/;

const rel = (file: string) => file.slice(SRC.length + 1);

describe('page width', () => {
	it('caps no route container', () => {
		const offenders: string[] = [];
		for (const file of sourceFiles(APP_ROUTES, ROUTE_FILE)) {
			const markup = readFileSync(file, 'utf8').split('</script>').at(-1) ?? '';
			const cap = ROOT.exec(markup)?.[1].match(ANY_CAP);
			if (cap) offenders.push(`${rel(file)}: ${cap[0]}`);
		}
		expect(offenders).toEqual([]);
	});

	it('caps no page section at a page width', () => {
		const offenders: string[] = [];
		const files = [
			...sourceFiles(APP_ROUTES, /\.svelte$/),
			...sourceFiles(COMPONENTS, /\.svelte$/)
		];
		for (const file of files) {
			if (CENTRED.some((dir) => file.startsWith(dir))) continue;
			for (const [, classes] of readFileSync(file, 'utf8').matchAll(BLOCK)) {
				const cap = classes.match(WIDE_CAP);
				if (cap) offenders.push(`${rel(file)}: ${cap[0]}`);
			}
		}
		expect(offenders).toEqual([]);
	});
});
