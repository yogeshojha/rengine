import { describe, expect, it } from 'vitest';
import { askScopeParams, readAskScope } from './link-scope';

describe('Ask landing filters', () => {
	it('retains all filters across refresh without replaying the question', () => {
		const params = new URLSearchParams('target=a&target=b&org=team&tag=prod&scan=run&q=summary');
		const { scope, scanId } = readAskScope(params);
		expect(scope).toEqual({ targetIds: ['a', 'b'], organizationId: 'team', tagId: 'prod' });
		expect(scanId).toBe('run');
		const landing = askScopeParams(scope, scanId);
		expect(landing.has('q')).toBe(false);
		expect(readAskScope(new URLSearchParams(landing.toString()))).toEqual({ scope, scanId });
	});

	it('drops the previous scan when the target selection changes', () => {
		expect(askScopeParams({ tagId: 'prod' }, null).toString()).toBe('tag=prod');
		expect(askScopeParams({}, null).toString()).toBe('');
	});
});
