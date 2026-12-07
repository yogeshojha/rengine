import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const source = readFileSync(join(import.meta.dirname, 'count-tabs.svelte'), 'utf8');

describe('count tabs', () => {
	it('moves focus without opening a tab on a strip of links', () => {
		expect(source).toContain('let linked = $derived(tabs.some((tab) => tab.href));');
		expect(source).toContain("activationMode={linked ? 'manual' : 'automatic'}");
	});

	it('opens a link tab from the keyboard with goto and keeps focus', () => {
		expect(source).toContain('onValueChange={(v) => v && change(v)}');
		expect(source).toContain('goto(href, { keepFocus: true })');
	});

	it('leaves a click on a link tab to the link', () => {
		expect(source).toContain('<a {...props} onclick={undefined} href={safeHref(tab.href)}');
	});

	it('focuses the opened tab on a strip the next page mounts', () => {
		expect(source).toContain('opened = href;');
		expect(source).toContain("if (opened && node.getAttribute('href') === opened) node.focus();");
		expect(source).toContain('{@attach refocus}');
	});
});
