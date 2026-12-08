export type NoteInline =
	| { kind: 'text'; text: string }
	| { kind: 'code'; text: string }
	| { kind: 'strong'; text: string }
	| { kind: 'link'; text: string; href: string };

export interface NoteItem {
	depth: number;
	inline: NoteInline[];
}

export type NoteBlock =
	| { kind: 'heading'; inline: NoteInline[] }
	| { kind: 'paragraph'; inline: NoteInline[] }
	| { kind: 'list'; items: NoteItem[] }
	| { kind: 'code'; text: string };

const INLINE =
	/`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>()[\]]+)/g;
const HEADING = /^#{1,6}\s+(.*?)\s*#*$/;
const ITEM = /^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$/;
const FENCE = /^\s*(```|~~~)/;
const RULE = /^\s*([-*_])(?:\s*\1){2,}\s*$/;
const COMMENT = /<!--[\s\S]*?-->/g;
const TRAILING = /[.,;:!?]+$/;
const ISSUE = /^https?:\/\/github\.com\/[^/\s]+\/[^/\s]+\/(?:pull|issues)\/(\d+)$/;
const COMPARE = /^https?:\/\/github\.com\/[^/\s]+\/[^/\s]+\/compare\/([^/\s]+)$/;
const MAX_DEPTH = 2;
const INDENT = 2;

/** The text a bare link is shown as. */
export function linkText(href: string): string {
	const issue = href.match(ISSUE);
	if (issue) return `#${issue[1]}`;
	const compare = href.match(COMPARE);
	if (compare) return compare[1];
	return href.replace(/^https?:\/\//, '');
}

/** One line of notes as text, code, strong and link runs. */
export function parseInline(source: string): NoteInline[] {
	const out: NoteInline[] = [];
	const text = (value: string) => {
		if (!value) return;
		const last = out.at(-1);
		if (last?.kind === 'text') last.text += value;
		else out.push({ kind: 'text', text: value });
	};
	let at = 0;
	for (const found of source.matchAll(INLINE)) {
		text(source.slice(at, found.index));
		at = found.index + found[0].length;
		const [, code, strong, label, target, bare] = found;
		if (code !== undefined) out.push({ kind: 'code', text: code });
		else if (strong !== undefined) out.push({ kind: 'strong', text: strong });
		else if (label !== undefined) out.push({ kind: 'link', text: label, href: target });
		else {
			const tail = bare.match(TRAILING)?.[0] ?? '';
			const href = tail ? bare.slice(0, -tail.length) : bare;
			out.push({ kind: 'link', text: linkText(href), href });
			text(tail);
		}
	}
	text(source.slice(at));
	return out;
}

/** Release notes as headings, paragraphs, lists and code blocks. */
export function parseNotes(source: string): NoteBlock[] {
	const blocks: NoteBlock[] = [];
	let paragraph: string[] = [];
	let items: { depth: number; text: string }[] = [];
	let fence: string[] | null = null;

	const flushParagraph = () => {
		if (paragraph.length)
			blocks.push({ kind: 'paragraph', inline: parseInline(paragraph.join(' ')) });
		paragraph = [];
	};
	const flushList = () => {
		if (items.length)
			blocks.push({
				kind: 'list',
				items: items.map((item) => ({ depth: item.depth, inline: parseInline(item.text) }))
			});
		items = [];
	};
	const flush = () => {
		flushParagraph();
		flushList();
	};

	for (const raw of source.replace(COMMENT, '').split('\n')) {
		if (fence) {
			if (FENCE.test(raw)) {
				blocks.push({ kind: 'code', text: fence.join('\n') });
				fence = null;
			} else fence.push(raw);
			continue;
		}
		if (FENCE.test(raw)) {
			flush();
			fence = [];
			continue;
		}
		const line = raw.trimEnd();
		if (!line.trim() || RULE.test(line)) {
			flush();
			continue;
		}
		const heading = line.match(HEADING);
		if (heading) {
			flush();
			blocks.push({ kind: 'heading', inline: parseInline(heading[1]) });
			continue;
		}
		const item = line.match(ITEM);
		if (item) {
			flushParagraph();
			const depth = Math.min(MAX_DEPTH, Math.floor(item[1].replace(/\t/g, '  ').length / INDENT));
			items.push({ depth, text: item[2] });
			continue;
		}
		if (items.length && /^\s/.test(line)) items[items.length - 1].text += ` ${line.trim()}`;
		else {
			flushList();
			paragraph.push(line.trim());
		}
	}
	if (fence?.length) blocks.push({ kind: 'code', text: fence.join('\n') });
	flush();
	return blocks;
}
