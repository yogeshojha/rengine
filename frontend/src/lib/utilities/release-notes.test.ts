import { describe, expect, it } from 'vitest';
import { linkText, parseInline, parseNotes } from './release-notes';

describe('release notes', () => {
	it('reads headings, lists and paragraphs', () => {
		const blocks = parseNotes(
			[
				'### Fixed',
				'- one',
				'- two',
				'',
				'A paragraph',
				'on two lines.',
				'',
				'## Security ##'
			].join('\n')
		);

		expect(blocks.map((block) => block.kind)).toEqual(['heading', 'list', 'paragraph', 'heading']);
		expect(blocks[0]).toEqual({ kind: 'heading', inline: [{ kind: 'text', text: 'Fixed' }] });
		expect(blocks[1].kind === 'list' && blocks[1].items.map((item) => item.depth)).toEqual([0, 0]);
		expect(blocks[2]).toEqual({
			kind: 'paragraph',
			inline: [{ kind: 'text', text: 'A paragraph on two lines.' }]
		});
		expect(blocks[3]).toEqual({ kind: 'heading', inline: [{ kind: 'text', text: 'Security' }] });
	});

	it('keeps nesting and joins a wrapped item', () => {
		const [list] = parseNotes(['* top', '  * nested', '      * deep', '  wrapped'].join('\n'));

		expect(list.kind).toBe('list');
		if (list.kind !== 'list') return;
		expect(list.items.map((item) => item.depth)).toEqual([0, 1, 2]);
		expect(list.items[2].inline).toEqual([{ kind: 'text', text: 'deep wrapped' }]);
	});

	it('reads numbered items as a list', () => {
		const [list] = parseNotes('1. first\n2) second');

		expect(list.kind === 'list' && list.items.length).toBe(2);
	});

	it('keeps a fenced block as code', () => {
		const blocks = parseNotes(
			['Run:', '```bash', 'sudo rengine update', '# **kept**', '```'].join('\n')
		);

		expect(blocks[1]).toEqual({ kind: 'code', text: 'sudo rengine update\n# **kept**' });
	});

	it('drops comments and rules', () => {
		const blocks = parseNotes('<!-- generated\nby a workflow -->\n---\nText');

		expect(blocks).toEqual([{ kind: 'paragraph', inline: [{ kind: 'text', text: 'Text' }] }]);
	});

	it('reads code, strong and links inside a line', () => {
		expect(
			parseInline('Set `API_RELOAD` to **false**, see [the guide](https://rengine.wiki/x).')
		).toEqual([
			{ kind: 'text', text: 'Set ' },
			{ kind: 'code', text: 'API_RELOAD' },
			{ kind: 'text', text: ' to ' },
			{ kind: 'strong', text: 'false' },
			{ kind: 'text', text: ', see ' },
			{ kind: 'link', text: 'the guide', href: 'https://rengine.wiki/x' },
			{ kind: 'text', text: '.' }
		]);
	});

	it('links a bare address and leaves its closing punctuation as text', () => {
		expect(parseInline('by @someone in https://github.com/yogeshojha/rengine/pull/1412.')).toEqual([
			{ kind: 'text', text: 'by @someone in ' },
			{ kind: 'link', text: '#1412', href: 'https://github.com/yogeshojha/rengine/pull/1412' },
			{ kind: 'text', text: '.' }
		]);
	});

	it('links only http and https targets', () => {
		expect(parseInline('[run](javascript:alert(1)) and <img src=x onerror=alert(1)>')).toEqual([
			{ kind: 'text', text: '[run](javascript:alert(1)) and <img src=x onerror=alert(1)>' }
		]);
	});

	it('names a bare link by what it points at', () => {
		expect(linkText('https://github.com/yogeshojha/rengine/issues/7')).toBe('#7');
		expect(linkText('https://github.com/yogeshojha/rengine/compare/v3.0.0...v3.0.1')).toBe(
			'v3.0.0...v3.0.1'
		);
		expect(linkText('https://rengine.wiki/pentesters/update/')).toBe(
			'rengine.wiki/pentesters/update/'
		);
	});

	it('leaves an identifier with underscores as text', () => {
		expect(parseInline('scan_surface_items and __init__.py')).toEqual([
			{ kind: 'text', text: 'scan_surface_items and __init__.py' }
		]);
	});
});
