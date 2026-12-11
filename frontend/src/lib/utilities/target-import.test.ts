import { describe, expect, it } from 'vitest';
import { parseTargetCsv } from './target-import';

describe('parseTargetCsv', () => {
	it('reads the seeds column under a header row', () => {
		const csv =
			'target_value,tags,seeds\n' +
			'example.com,prod,"a.example.com, b.example.com;c.example.com d.example.com"\n' +
			'example.org,,\n';
		expect(parseTargetCsv(csv)).toEqual([
			{
				target_value: 'example.com',
				tags: ['prod'],
				seeds: ['a.example.com', 'b.example.com', 'c.example.com', 'd.example.com']
			},
			{ target_value: 'example.org' }
		]);
	});

	it('takes seed and subdomains as the column name', () => {
		expect(parseTargetCsv('domain,seed\nexample.com,a.example.com')[0].seeds).toEqual([
			'a.example.com'
		]);
		expect(parseTargetCsv('Target, Subdomains\nexample.com,a.example.com')[0].seeds).toEqual([
			'a.example.com'
		]);
	});

	it('reads four columns by position and no seeds without a header row', () => {
		expect(parseTargetCsv('example.com,"prod, web",Acme,Example,a.example.com\n')).toEqual([
			{
				target_value: 'example.com',
				tags: ['prod', 'web'],
				organizations: ['Acme'],
				display_name: 'Example'
			}
		]);
	});

	it('skips a row with no target', () => {
		expect(parseTargetCsv('target,seeds\n,a.example.com\n\nexample.com,\n')).toEqual([
			{ target_value: 'example.com' }
		]);
		expect(parseTargetCsv('')).toEqual([]);
	});
});
