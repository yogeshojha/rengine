// column breakpoints read @container/scans
export const COL = {
	select: 'w-6 shrink-0',
	target: 'min-w-[200px] max-w-[420px] flex-1',
	status: 'ml-auto w-[124px] shrink-0',
	findings: 'w-[150px] shrink-0',
	assets: 'hidden w-[240px] shrink-0 @5xl/scans:flex',
	change: 'hidden w-[96px] shrink-0 @min-[74rem]/scans:flex',
	engine: 'hidden w-[150px] shrink-0 @min-[84rem]/scans:block',
	duration: 'hidden w-[64px] shrink-0 justify-end @min-[70rem]/scans:flex',
	started: 'flex w-[72px] shrink-0 justify-end',
	actions: 'sticky right-0 z-10 -mr-4 flex w-[80px] shrink-0 justify-end self-stretch pr-4 pl-1'
} as const;

// the pinned actions cell repaints the tint of the row under it
export const ACTIONS_HEAD = 'bg-[color-mix(in_oklch,var(--muted)_20%,var(--card))]';
export function actionsTone(state: { selected: boolean; expanded: boolean; focused: boolean }) {
	if (state.selected) return 'bg-[color-mix(in_oklch,var(--primary)_5%,var(--card))]';
	if (state.focused) return 'bg-[color-mix(in_oklch,var(--muted)_40%,var(--card))]';
	if (state.expanded) return 'bg-[color-mix(in_oklch,var(--muted)_25%,var(--card))]';
	return 'bg-card group-hover/row:bg-[color-mix(in_oklch,var(--muted)_30%,var(--card))]';
}
