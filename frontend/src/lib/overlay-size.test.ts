import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const SRC = join(import.meta.dirname, '..');
const OPENING = /<(Sheet|Dialog)\.Content\b/g;
const WIDTH = /(?<![\w-])(?:(?:sm|md|lg|xl|2xl):)?(?:max-w-|w-\[)/;
const FLEX_BODIES = new Set([
	'lib/components/whois/whois-detail-dialog.svelte',
	'lib/components/issue-trackers/file-issues-dialog.svelte'
]);

const rel = (file: string) => file.slice(SRC.length + 1);

function openingTag(source: string, from: number): string {
	let depth = 0;
	let quote = '';
	for (let i = from; i < source.length; i++) {
		const char = source[i];
		if (quote) {
			if (char === quote) quote = '';
		} else if (depth === 0 && (char === '"' || char === "'")) quote = char;
		else if (char === '{') depth++;
		else if (char === '}') depth--;
		else if (char === '>' && depth === 0) return source.slice(from, i);
	}
	return source.slice(from);
}

function overlays(): { file: string; kind: string; tag: string }[] {
	const found = [];
	for (const file of sourceFiles(SRC, /\.svelte$/)) {
		const source = readFileSync(file, 'utf8');
		for (const match of source.matchAll(OPENING)) {
			const tag = openingTag(source, match.index + match[0].length);
			if (!tag.includes('side="bottom"')) found.push({ file: rel(file), kind: match[1], tag });
		}
	}
	return found;
}

describe('overlay size', () => {
	it('names a size on every sheet and dialog', () => {
		const offenders = overlays()
			.filter((overlay) => !/\ssize=/.test(overlay.tag))
			.map((overlay) => `${overlay.file}: ${overlay.kind}.Content`);
		expect(offenders).toEqual([]);
	});

	it('sets no width beside the size', () => {
		const offenders = overlays()
			.filter((overlay) => WIDTH.test(overlay.tag.match(/class="([^"]*)"/)?.[1] ?? ''))
			.map((overlay) => `${overlay.file}: ${overlay.kind}.Content`);
		expect(offenders).toEqual([]);
	});

	it('bounds a height-capped dialog with grid rows', () => {
		const offenders = overlays()
			.filter((overlay) => overlay.kind === 'Dialog' && !FLEX_BODIES.has(overlay.file))
			.filter((overlay) => {
				const classes = overlay.tag.match(/class="([^"]*)"/)?.[1] ?? '';
				return /\bmax-h-/.test(classes) && /\bflex-col\b/.test(classes);
			})
			.map((overlay) => `${overlay.file}: Dialog.Content`);
		expect(offenders).toEqual([]);
	});
});
