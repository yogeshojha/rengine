import { describe, expect, it } from 'vitest';
import { PROGRAM_SORTS, programSorts } from './bounty-programs';

describe('programSorts', () => {
	it('offers the account sort to a holder of Bounty Hub alone', () => {
		expect(programSorts(true)).toEqual(PROGRAM_SORTS);
		expect(programSorts(false).map((s) => s.value)).toEqual(['age', 'name', 'payout']);
	});
});
