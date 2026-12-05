import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const SRC = join(import.meta.dirname, '..');
const FIELD = 'lib/components/password-field.svelte';
const PASSWORD_TYPE = /type=(?:"password"|\{[^}]*'password'[^}]*\})/;

const rel = (file: string) => file.slice(SRC.length + 1);

describe('secret input', () => {
	it('renders every secret input through password-field', () => {
		const offenders = sourceFiles(SRC, /\.svelte$/)
			.map(rel)
			.filter((file) => file !== FIELD)
			.filter((file) => PASSWORD_TYPE.test(readFileSync(join(SRC, file), 'utf8')));
		expect(offenders).toEqual([]);
	});
});
