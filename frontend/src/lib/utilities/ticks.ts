const STEPS = [1, 2, 5, 10];

export function countTicks(max: number, target = 3): number[] {
	if (!(max > 0)) return [0];
	const raw = max / target;
	const pow = 10 ** Math.floor(Math.log10(raw));
	const step = Math.max(1, STEPS.map((m) => m * pow).find((s) => s >= raw) ?? 10 * pow);
	const ticks: number[] = [];
	for (let v = 0; v <= max; v += step) ticks.push(v);
	return ticks;
}
