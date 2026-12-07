import {
	CSV_NAME,
	CSV_ORGANIZATIONS,
	CSV_POSITIONS,
	CSV_SEEDS,
	CSV_TAGS,
	CSV_TARGET
} from '$lib/config/target-import';
import type { TargetImportItem } from '$lib/types/target';

function csvRows(text: string): string[][] {
	const rows: string[][] = [];
	let row: string[] = [];
	let cell = '';
	let quoted = false;
	for (let i = 0; i < text.length; i++) {
		const ch = text[i];
		if (quoted) {
			if (ch !== '"') cell += ch;
			else if (text[i + 1] === '"') {
				cell += '"';
				i++;
			} else quoted = false;
		} else if (ch === '"' && cell === '') {
			quoted = true;
		} else if (ch === ',') {
			row.push(cell);
			cell = '';
		} else if (ch === '\n' || ch === '\r') {
			if (ch === '\r' && text[i + 1] === '\n') i++;
			rows.push(row.length || cell ? [...row, cell] : []);
			row = [];
			cell = '';
		} else {
			cell += ch;
		}
	}
	if (row.length || cell) rows.push([...row, cell]);
	return rows;
}

/** Rows of a CSV file as import items, read by header when the first row names the target column. */
export function parseTargetCsv(text: string): TargetImportItem[] {
	const rows = csvRows(text);
	if (rows.length === 0) return [];
	const header = rows[0].map((c) => c.trim().toLowerCase());
	const named = header.some((c) => CSV_TARGET.includes(c));
	const columns = named ? header : CSV_POSITIONS;
	const value = (row: string[], keys: string[]) => {
		const key = keys.find((k) => columns.includes(k));
		return key === undefined ? '' : (row[columns.indexOf(key)] ?? '').trim();
	};
	const list = (row: string[], keys: string[], separator: string | RegExp = ',') =>
		value(row, keys)
			.split(separator)
			.map((part) => part.trim())
			.filter(Boolean);

	const items: TargetImportItem[] = [];
	for (const row of named ? rows.slice(1) : rows) {
		const target_value = value(row, CSV_TARGET);
		if (!target_value) continue;
		const item: TargetImportItem = { target_value };
		const tags = list(row, CSV_TAGS);
		const organizations = list(row, CSV_ORGANIZATIONS);
		const display_name = value(row, CSV_NAME);
		const seeds = list(row, CSV_SEEDS, /[;,\s]+/);
		if (tags.length > 0) item.tags = tags;
		if (organizations.length > 0) item.organizations = organizations;
		if (display_name) item.display_name = display_name;
		if (seeds.length > 0) item.seeds = seeds;
		items.push(item);
	}
	return items;
}
