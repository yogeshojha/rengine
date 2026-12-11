import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parse } from 'svelte/compiler';
import { describe, expect, it } from 'vitest';
import { sourceFiles } from './test-utils/source-files';

const ROOT = join(import.meta.dirname, '..');

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Node = any;

const MONO = /(^|[\s'"`{])font-mono(?![\w-])/;
const SANS = /(^|[\s'"`{])font-sans(?![\w-])/;
const SKIP = new Set(['attributes', 'parent', 'metadata']);

// formatters of a count, a time, a size, a score or an amount
const QUANTITY = new Set([
	'compactCount',
	'durationLabel',
	'elapsedText',
	'epssLabel',
	'epssPercent',
	'formatBytes',
	'formatCallCost',
	'formatClock',
	'formatCost',
	'formatCount',
	'formatDate',
	'formatDateTime',
	'formatDay',
	'formatDayOrDate',
	'formatMilliseconds',
	'formatMoney',
	'formatMonies',
	'formatMonthDay',
	'formatMonthYear',
	'formatPayout',
	'formatRate',
	'formatResponseTime',
	'formatSeconds',
	'formatShortDate',
	'percentLabel',
	'percentileLabel',
	'plural',
	'relativeTime',
	'relativeTimeLong',
	'runLabel',
	'toFixed'
]);

const rel = (file: string) => file.slice(ROOT.length + 1);

function quantity(node: Node): string | null {
	if (!node || typeof node !== 'object') return null;
	if (Array.isArray(node)) {
		for (const child of node) {
			const hit = quantity(child);
			if (hit) return hit;
		}
		return null;
	}
	if (node.type === 'CallExpression') {
		const callee = node.callee;
		const name = callee?.type === 'MemberExpression' ? callee.property?.name : callee?.name;
		if (QUANTITY.has(name)) return name;
	}
	for (const [key, value] of Object.entries(node)) {
		if (SKIP.has(key)) continue;
		const hit = quantity(value);
		if (hit) return hit;
	}
	return null;
}

function scan(node: Node, mono: boolean, source: string, hits: string[]): void {
	if (!node || typeof node !== 'object') return;
	if (Array.isArray(node)) {
		for (const child of node) scan(child, mono, source, hits);
		return;
	}
	let inside = mono;
	if (Array.isArray(node.attributes)) {
		const attr = node.attributes.find((a: Node) => a.type === 'Attribute' && a.name === 'class');
		const text = attr ? source.slice(attr.start, attr.end) : '';
		if (MONO.test(text)) inside = true;
		else if (SANS.test(text)) inside = false;
	}
	if (node.type === 'ExpressionTag') {
		const name = inside ? quantity(node.expression) : null;
		if (name) hits.push(`${source.slice(0, node.start).split('\n').length} ${name}`);
		return;
	}
	for (const [key, value] of Object.entries(node)) {
		if (SKIP.has(key)) continue;
		scan(value, inside, source, hits);
	}
}

describe('monospace', () => {
	it('draws counts, times, sizes, scores and amounts in the body face', () => {
		const offenders: string[] = [];
		for (const file of sourceFiles(ROOT, /\.svelte$/)) {
			const source = readFileSync(file, 'utf8');
			if (!source.includes('font-mono')) continue;
			const hits: string[] = [];
			scan(parse(source, { modern: true }).fragment, false, source, hits);
			offenders.push(...hits.map((hit) => `${rel(file)}:${hit}`));
		}
		expect(offenders).toEqual([]);
	});
});
