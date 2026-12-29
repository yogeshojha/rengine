import type { EngineChange } from '$lib/types/ask';
import { INTENSITY_LABELS, type EngineCatalog } from '$lib/types/scan-engine';

export const ENABLED = 'enabled';
const NONE = 'None';
const ENGINE_FIELDS: Record<string, string> = {
	name: 'Name',
	description: 'Description',
	intensity: 'Intensity'
};

export interface ChangeRow {
	key: string;
	label: string;
	before: string;
	after: string;
}

export interface ChangeGroup {
	key: string;
	title: string;
	state: 'on' | 'off' | null;
	rows: ChangeRow[];
}

function shown(value: unknown, labels?: Record<string, string> | null): string {
	if (Array.isArray(value)) {
		return value.length ? value.map((v) => shown(v, labels)).join(', ') : NONE;
	}
	if (typeof value === 'boolean') return value ? 'On' : 'Off';
	if (value === null || value === undefined || value === '') return NONE;
	return labels?.[String(value)] ?? String(value);
}

export function groupChanges(
	changes: EngineChange[],
	catalog: EngineCatalog | null
): ChangeGroup[] {
	const groups: ChangeGroup[] = [];
	const engine = changes.filter((c) => !c.stage);
	if (engine.length) {
		groups.push({
			key: '',
			title: 'Engine',
			state: null,
			rows: engine.map((c) => {
				const labels = c.field === 'intensity' ? INTENSITY_LABELS : null;
				return {
					key: c.field,
					label: ENGINE_FIELDS[c.field] ?? c.field,
					before: shown(c.before, labels),
					after: shown(c.after, labels)
				};
			})
		});
	}
	const byStage = new Map<string, EngineChange[]>();
	for (const c of changes) {
		if (c.stage) byStage.set(c.stage, [...(byStage.get(c.stage) ?? []), c]);
	}
	for (const [name, list] of byStage) {
		const spec = catalog?.stages.find((s) => s.name === name);
		const toggle = list.find((c) => c.field === ENABLED);
		groups.push({
			key: name,
			title: spec?.title ?? name,
			state: toggle ? (toggle.after ? 'on' : 'off') : null,
			rows: list
				.filter((c) => c.field !== ENABLED)
				.map((c) => {
					const field = spec?.fields.find((f) => f.name === c.field);
					return {
						key: c.field,
						label: field?.title ?? c.field,
						before: shown(c.before, field?.option_labels),
						after: shown(c.after, field?.option_labels)
					};
				})
		});
	}
	return groups;
}
