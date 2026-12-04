import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('$app/environment', () => ({ browser: false }));

const { previousPage } = await import('./previous-page.svelte');

describe('previous page', () => {
	beforeEach(() => previousPage.clear());

	it('reads a navigation to the recorded page as a return', () => {
		previousPage.record('/scans/s1', { label: 'example.com', href: '/targets/t1' });
		expect(previousPage.returns('/scans/s1', '/targets/t1')).toBe(true);
		expect(previousPage.returns('/scans/s1', '/targets/t2')).toBe(false);
		expect(previousPage.returns('/targets/t1', '/scans/s1')).toBe(false);
	});

	it('compares the query string too', () => {
		previousPage.record('/scans/s1', { label: 'Targets', href: '/targets?tag=a' });
		expect(previousPage.returns('/scans/s1', '/targets')).toBe(false);
		expect(previousPage.returns('/scans/s1', '/targets?tag=a')).toBe(true);
	});
});
