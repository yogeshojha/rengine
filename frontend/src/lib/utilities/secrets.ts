import type { CodeLang } from './code-highlight';
import { VALUE_GROUPING } from '$lib/config/secrets';

const HTML_HINT = /<\/?[a-z][\s\S]*>/i;
const JSON_HINT = /^\s*[[{]/;
const JS_HINT = /\b(const|let|var|function|=>|return|import|export)\b|[;{}]\s*$/m;
const CSS_HINT = /[.#]?[a-z-]+\s*\{[^}]*:[^}]*\}/i;

/** Best-effort language for a stored context window. */
export function contextLang(text: string | null | undefined): CodeLang {
	if (!text) return 'text';
	if (HTML_HINT.test(text)) return 'html';
	if (JSON_HINT.test(text)) return 'json';
	if (JS_HINT.test(text)) return 'js';
	if (CSS_HINT.test(text)) return 'css';
	return 'text';
}

export const META_LABELS: Record<string, string> = {
	alg: 'Algorithm',
	typ: 'Type',
	iss: 'Issuer',
	aud: 'Audience',
	exp: 'Expires',
	expired: 'Expired',
	domain: 'Domain',
	scheme: 'Scheme',
	username: 'Username',
	host: 'Host',
	port: 'Port',
	algorithm: 'Algorithm',
	complete: 'Complete'
};

export function metaLabel(key: string): string {
	return META_LABELS[key] ?? key;
}

/** The group dimensions offered, without the value grouping when values are masked. */
export function secretGroupings<T extends { key: string }>(
	dimensions: readonly T[],
	holdsValues: boolean
): T[] {
	return holdsValues ? [...dimensions] : dimensions.filter((d) => d.key !== VALUE_GROUPING);
}

/** The grouping a URL names, or none for the value grouping when values are masked. */
export function secretGroupFrom(key: string | null, holdsValues: boolean): string {
	if (!key || (!holdsValues && key === VALUE_GROUPING)) return '';
	return key;
}
