import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const SRC = join(import.meta.dirname, '..');
const ROW = /<SettingRow\b/g;
const CONTROL = /<(PasswordField|Input|Textarea)\b/;
const ROW_NAME = /\sfor=/;
const NAME = /\s(?:label|aria-label|aria-labelledby)=/;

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

describe('setting row label', () => {
	it('names the input of every setting row', () => {
		const offenders = sourceFiles(SRC, /\.svelte$/).flatMap((file) => {
			const source = readFileSync(file, 'utf8');
			return [...source.matchAll(ROW)].flatMap((match) => {
				const start = match.index + match[0].length;
				const row = openingTag(source, start);
				if (ROW_NAME.test(row)) return [];
				const end = source.indexOf('</SettingRow>', start);
				const body = source.slice(start + row.length, end === -1 ? undefined : end);
				const control = CONTROL.exec(body);
				if (!control) return [];
				const tag = openingTag(body, control.index + control[0].length);
				return NAME.test(tag)
					? []
					: [`${rel(file)}:${source.slice(0, match.index).split('\n').length}`];
			});
		});
		expect(offenders).toEqual([]);
	});
});
