import { describe, expect, it } from 'vitest';
import { orderStarters, starterDetail } from './starters';

const item = {
	key: 'new_week',
	question: 'Which web assets appeared in the last 7 days',
	statement: 'new web assets',
	dimension: 'web_assets',
	query: 'is:new',
	count: 23,
	capped: false,
	covered: 4,
	cause: null
};

describe('Ask suggestions', () => {
	it('gives different dimensions the first slots and keeps the remaining choices', () => {
		const items = ['findings', 'web_assets', 'findings', 'web_assets', 'services'].map(
			(dimension, i) => ({ ...item, dimension, key: String(i) })
		);
		expect(orderStarters(items).map((s) => s.key)).toEqual(['0', '1', '4', '2', '3']);
		expect(orderStarters([item])).toEqual([item]);
	});
	it('separates target coverage from the largest group of matches', () => {
		const warning = '4 of 10 targets checked';
		expect(starterDetail(item, 10)).toEqual({ warning, detail: '' });
		expect(starterDetail({ ...item, covered: null }, 10)).toEqual({ warning: '', detail: '' });
		expect(starterDetail(item, 4)).toEqual({ warning: '', detail: '4 of 4 targets checked' });
		const cause = {
			key: 'target',
			label: 'example.org',
			value: 'example.org',
			count: 12,
			one: 'target'
		};
		expect(starterDetail({ ...item, cause }, 10)).toEqual({
			warning,
			detail: '12 of 23 on example.org'
		});
		expect(starterDetail({ ...item, cause, capped: true }, 10)).toEqual({
			warning,
			detail: '12 on example.org'
		});
		expect(starterDetail({ ...item, cause }, 4)).toEqual({
			warning: '',
			detail: '12 of 23 on example.org'
		});
	});
});
