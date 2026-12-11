import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const source = readFileSync(join(import.meta.dirname, 'infostealer-watch.svelte'), 'utf8');

describe('infostealer watch', () => {
	it('disables Create tripwire without Tripwire editing', () => {
		const control = source.match(
			/<GrantedControl feature=\{Feature\.TRIPWIRES\}[\s\S]*?<\/GrantedControl>/
		);
		expect(control?.[0]).toContain('disabled={denied}');
		expect(control?.[0]).toContain('Create tripwire');
		expect(source.match(/Create tripwire/g)).toHaveLength(1);
	});
});
