import { api } from './client';
import type {
	BriefingDay,
	DashboardFinding,
	DashboardRisk,
	ReviewAction,
	ReviewEvent,
	DashboardActivity,
	DashboardDiscovery,
	DashboardOverview,
	DashboardPrograms,
	DashboardReadiness,
	DashboardSurfaceRisk,
	DashboardWindow,
	DashboardWindowCounts,
	SurfaceRiskFilters
} from '$lib/types/dashboard';
import { appendTargetScope, type TargetScope } from '$lib/utilities/surface-scope';

const scoped = (projectId: string, scope: TargetScope, extra: Record<string, string> = {}) =>
	appendTargetScope(new URLSearchParams({ project_id: projectId, ...extra }), scope).toString();

export const dashboardApi = {
	evidence(projectId: string, scope: TargetScope, start: string, end: string, offset = 0) {
		return api.get<BriefingDay>(
			`/dashboard/evidence?${scoped(projectId, scope, { start, end, offset: String(offset) })}`
		);
	},
	queue(projectId: string, scope: TargetScope, offset: number) {
		return api.get<DashboardRisk>(
			`/dashboard/queue?${scoped(projectId, scope, { offset: String(offset) })}`
		);
	},
	reviews(projectId: string, ids: string[]) {
		const params = new URLSearchParams({ project_id: projectId });
		for (const id of ids) params.append('finding_id', id);
		return api.get<ReviewEvent[]>(`/dashboard/reviews?${params}`);
	},
	reviewHistory(projectId: string, id: string, before: number) {
		return api.get<ReviewEvent[]>(
			`/dashboard/reviews/${id}?project_id=${projectId}&before=${before}`
		);
	},
	changeReview(
		projectId: string,
		f: DashboardFinding,
		action: ReviewAction,
		previous: string | null
	) {
		return api.post<ReviewEvent>(`/dashboard/reviews/${f.id}?project_id=${projectId}`, {
			action,
			previous,
			host_count: f.host_count,
			finding_count: f.finding_count,
			latest_at: f.latest_at ?? f.discovered_at
		});
	},
	async overview(
		projectId: string,
		window: DashboardWindow,
		scope: TargetScope = {}
	): Promise<DashboardOverview> {
		return api.get<DashboardOverview>(
			`/dashboard/overview?${scoped(projectId, scope, { window })}`
		);
	},
	async window(
		projectId: string,
		window: DashboardWindow,
		scope: TargetScope = {}
	): Promise<DashboardWindowCounts> {
		return api.get<DashboardWindowCounts>(
			`/dashboard/window?${scoped(projectId, scope, { window })}`
		);
	},
	async discovery(projectId: string): Promise<DashboardDiscovery> {
		return api.get<DashboardDiscovery>(`/dashboard/discovery?project_id=${projectId}`);
	},
	async readiness(): Promise<DashboardReadiness> {
		return api.get<DashboardReadiness>('/dashboard/readiness');
	},
	async activity(
		projectId: string,
		window: DashboardWindow,
		scope: TargetScope = {}
	): Promise<DashboardActivity> {
		return api.get<DashboardActivity>(
			`/dashboard/activity?${scoped(projectId, scope, { window })}`
		);
	},
	async surfaceRisk(
		projectId: string,
		filters: SurfaceRiskFilters = {}
	): Promise<DashboardSurfaceRisk> {
		const scope: TargetScope = {
			targetIds: filters.targetIds,
			organizationId: filters.organizationId ?? undefined,
			tagId: filters.tagId ?? undefined
		};
		return api.get<DashboardSurfaceRisk>(`/dashboard/surface-risk?${scoped(projectId, scope)}`);
	},
	async programs(projectId: string, window: DashboardWindow): Promise<DashboardPrograms> {
		return api.get<DashboardPrograms>(
			`/dashboard/programs?project_id=${projectId}&window=${window}`
		);
	}
};
