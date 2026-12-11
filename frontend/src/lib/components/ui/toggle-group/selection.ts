export function keepsSelection(held: unknown, next: unknown): boolean {
	return next === '' && !!held;
}
