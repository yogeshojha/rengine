import { ActivityKind } from '$lib/config/dashboard';
import { ROUTES } from '$lib/config/routes';
import type { DashboardEvent, DashboardTargetRow } from '$lib/types/dashboard';
import type { ScanRead } from '$lib/types/scan';
import { SCAN_STATUS_LABEL } from '$lib/utilities/scan-status';

export function activityLink(event: DashboardEvent) {
	switch (event.kind) {
		case ActivityKind.Run:
			return event.scan_id ? ROUTES.scan(event.scan_id) : undefined;
		case ActivityKind.Intel:
			return event.scan_id ? ROUTES.scanTab(event.scan_id, 'vulnerabilities') : undefined;
		case ActivityKind.Watch:
			return event.watch_id ? ROUTES.bountyWatch(event.watch_id) : undefined;
		case ActivityKind.Program:
			return event.handle ? ROUTES.bountyHub(event.handle, event.platform ?? undefined) : undefined;
		case ActivityKind.Connector:
			return ROUTES.connectors();
		default:
			return undefined;
	}
}

export function timeline(
	project: string,
	targets: Pick<DashboardTargetRow, 'id' | 'value'>[],
	runs: Pick<
		ScanRead,
		| 'id'
		| 'project_id'
		| 'target_id'
		| 'scope'
		| 'engine_name'
		| 'status'
		| 'started_at'
		| 'created_at'
	>[],
	stage: (id: string) => string | undefined,
	events: DashboardEvent[]
) {
	const names = new Map(targets.map((t) => [t.id, t.value]));
	const finished = new Set(events.filter((e) => e.kind === ActivityKind.Run).map((e) => e.scan_id));
	const current = runs
		.filter(
			(run) =>
				run.project_id === project &&
				run.scope === 'full' &&
				names.has(run.target_id) &&
				!finished.has(run.id)
		)
		.map((run) => ({
			at: run.started_at ?? run.created_at,
			title: names.get(run.target_id)!,
			label: SCAN_STATUS_LABEL[run.status],
			detail: [run.engine_name, stage(run.id)].filter(Boolean).join(' · '),
			href: ROUTES.scan(run.id),
			kind: ActivityKind.Run,
			tone: run.status
		}))
		.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
	const recent = events.map((e) => ({ ...e, href: activityLink(e) }));
	return { current, recent };
}
