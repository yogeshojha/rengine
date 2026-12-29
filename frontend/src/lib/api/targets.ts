import { api } from './client';
import type {
	Target,
	TargetCreate,
	TargetSeed,
	TargetSeedResult,
	TargetUpdate,
	TargetValidationRequest,
	TargetValidationResponse,
	TargetType,
	TargetBulkCreateRequest,
	TargetBulkCreateResponse,
	TargetImportRequest,
	EnrichmentKind,
	EnrichmentRefreshResponse
} from '$lib/types/target';

import type {
	TargetDetailRead,
	TargetBgpDetailResponse,
	TargetDnsDetailResponse
} from '$lib/types/target-detail';
import type { TargetSummaryRead } from '$lib/types/target-summary';
import type { InfostealerReport } from '$lib/types/infostealer';
import type { MobileAppsReport } from '$lib/types/mobile-apps';
import type { TargetAssetFilter, TargetAssetPage } from '$lib/types/target-asset';
import type { TargetPrograms, TargetRelations } from '$lib/types/relations';
import type { ProjectEstate, TargetEstate } from '$lib/types/estate';

import type { PaginatedResponse, TargetCounts } from '$lib/types/pagination';
import type { SignalFilter, SortDir, SortKey, TargetSummary } from '$lib/utilities/target-signals';

export const TARGET_INVENTORY_CHANGED = 'targets:inventory-changed';

function inventoryChanged() {
	if (typeof window !== 'undefined') window.dispatchEvent(new Event(TARGET_INVENTORY_CHANGED));
}

function afterImport(result: TargetBulkCreateResponse) {
	if (result.imported) inventoryChanged();
	return result;
}

interface ListTargetsParams {
	project_slug?: string;
	search?: string;
	organization_ids?: string[];
	tag_ids?: string[];
	target_type?: TargetType;
	signal?: SignalFilter | null;
	sort_by?: SortKey;
	sort_dir?: SortDir;
	page?: number;
	size?: number;
}

type TargetStatsParams = Pick<
	ListTargetsParams,
	'project_slug' | 'search' | 'organization_ids' | 'tag_ids' | 'target_type'
>;

type TargetCountParams = Pick<
	ListTargetsParams,
	'project_slug' | 'search' | 'organization_ids' | 'tag_ids' | 'signal'
>;

function buildTargetQuery(params: ListTargetsParams | TargetStatsParams): URLSearchParams {
	const sp = new URLSearchParams();
	if (params.project_slug) sp.append('project_slug', params.project_slug);
	if ('search' in params && params.search?.trim()) sp.append('search', params.search.trim());
	for (const id of params.organization_ids ?? []) sp.append('organization_ids', id);
	for (const id of params.tag_ids ?? []) sp.append('tag_ids', id);
	if (params.target_type) sp.append('target_type', params.target_type);
	return sp;
}

export const targetsApi = {
	async list(params?: ListTargetsParams): Promise<PaginatedResponse<Target>> {
		const sp = buildTargetQuery(params ?? {});
		if (params?.signal) sp.append('signal', params.signal);
		if (params?.sort_by) sp.append('sort_by', params.sort_by);
		if (params?.sort_dir) sp.append('sort_dir', params.sort_dir);
		if (params?.page) sp.append('page', params.page.toString());
		if (params?.size) sp.append('size', params.size.toString());

		const query = sp.toString();
		return api.get<PaginatedResponse<Target>>(query ? `/targets?${query}` : '/targets');
	},

	async listSeeds(targetId: string): Promise<TargetSeed[]> {
		return api.get<TargetSeed[]>(`/targets/${encodeURIComponent(targetId)}/seeds`);
	},

	async writeSeeds(targetId: string, values: string[], replace = false): Promise<TargetSeedResult> {
		return api.put<TargetSeedResult>(`/targets/${encodeURIComponent(targetId)}/seeds`, {
			values,
			replace
		});
	},

	async deleteSeed(targetId: string, seedId: string): Promise<void> {
		return api.delete<void>(
			`/targets/${encodeURIComponent(targetId)}/seeds/${encodeURIComponent(seedId)}`
		);
	},

	async getRelations(targetId: string, projectId: string): Promise<TargetRelations> {
		return api.get<TargetRelations>(
			`/targets/${encodeURIComponent(targetId)}/relations?project_id=${projectId}`
		);
	},

	async getEstate(
		targetId: string,
		projectId: string,
		scanId?: string | null
	): Promise<TargetEstate> {
		const params = new URLSearchParams({ project_id: projectId });
		if (scanId) params.set('scan_id', scanId);
		return api.get<TargetEstate>(
			`/targets/${encodeURIComponent(targetId)}/estate?${params.toString()}`
		);
	},

	async projectEstate(projectId: string): Promise<ProjectEstate> {
		return api.get<ProjectEstate>(`/targets/estate?project_id=${projectId}`);
	},

	async estateTriage(
		projectId: string,
		domains: string[],
		state: string
	): Promise<{ updated: number }> {
		return api.patch<{ updated: number }>(`/targets/estate/triage?project_id=${projectId}`, {
			domains,
			state
		});
	},

	async getPrograms(targetId: string, projectId: string): Promise<TargetPrograms> {
		return api.get<TargetPrograms>(
			`/targets/${encodeURIComponent(targetId)}/programs?project_id=${projectId}`
		);
	},

	async getStats(params: TargetStatsParams): Promise<TargetSummary> {
		const query = buildTargetQuery(params).toString();
		return api.get<TargetSummary>(`/targets/stats?${query}`);
	},

	async getMatchingIds(params: ListTargetsParams): Promise<string[]> {
		const sp = buildTargetQuery(params);
		if (params.signal) sp.append('signal', params.signal);
		return api.get<string[]>(`/targets/ids?${sp.toString()}`);
	},

	async bulkEnrich(targetIds: string[], kind: EnrichmentKind): Promise<{ queued: number }> {
		return api.post<{ queued: number }>('/targets/enrich/bulk', {
			target_ids: targetIds,
			kind
		});
	},

	async bulkAddTags(targetIds: string[], tagNames: string[]): Promise<{ updated: number }> {
		return api.post<{ updated: number }>('/targets/tags/bulk', {
			target_ids: targetIds,
			tag_names: tagNames
		});
	},

	async bulkAddOrganizations(
		targetIds: string[],
		organizationNames: string[]
	): Promise<{ updated: number }> {
		return api.post<{ updated: number }>('/targets/organizations/bulk', {
			target_ids: targetIds,
			organization_names: organizationNames
		});
	},

	async getCounts(params: TargetCountParams): Promise<TargetCounts> {
		const sp = buildTargetQuery(params);
		if (params.signal) sp.append('signal', params.signal);
		return api.get<TargetCounts>(`/targets/counts?${sp.toString()}`);
	},

	async get(targetId: string): Promise<Target> {
		return api.get<Target>(`/targets/${encodeURIComponent(targetId)}`);
	},

	async searchByValue(targetValue: string, projectSlug?: string): Promise<Target[]> {
		const sp = new URLSearchParams({ target_value: targetValue });
		if (projectSlug) sp.append('project_slug', projectSlug);
		const res = await api.get<PaginatedResponse<Target>>(`/targets/search?${sp}`);
		return res.items;
	},

	async create(data: TargetCreate): Promise<Target> {
		const target = await api.post<Target>('/targets', data);
		inventoryChanged();
		return target;
	},

	async update(targetId: string, data: TargetUpdate): Promise<Target> {
		return api.patch<Target>(`/targets/${encodeURIComponent(targetId)}`, data);
	},

	async delete(targetId: string): Promise<void> {
		await api.delete(`/targets/${encodeURIComponent(targetId)}`);
		inventoryChanged();
	},

	async validate(data: TargetValidationRequest): Promise<TargetValidationResponse> {
		return api.post<TargetValidationResponse>('/targets/validate', data);
	},

	async validateBatch(values: string[], projectSlug?: string): Promise<TargetValidationResponse[]> {
		return api.post<TargetValidationResponse[]>('/targets/validate/batch', {
			values,
			project_slug: projectSlug ?? null
		});
	},

	async bulkCreate(data: TargetBulkCreateRequest): Promise<TargetBulkCreateResponse> {
		return api.post<TargetBulkCreateResponse>('/targets/bulk', data).then(afterImport);
	},

	async importJson(data: TargetImportRequest): Promise<TargetBulkCreateResponse> {
		return api.post<TargetBulkCreateResponse>('/targets/import/json', data).then(afterImport);
	},

	async importCsv(
		projectSlug: string,
		file: File,
		organizationNames: string[] = [],
		tagNames: string[] = []
	): Promise<TargetBulkCreateResponse> {
		const formData = new FormData();
		formData.append('file', file);
		for (const name of organizationNames) formData.append('organization_names', name);
		for (const name of tagNames) formData.append('tag_names', name);
		return api
			.upload<TargetBulkCreateResponse>(
				`/targets/import/csv?project_slug=${encodeURIComponent(projectSlug)}`,
				formData
			)
			.then(afterImport);
	},

	async getDns(targetId: string): Promise<TargetDnsDetailResponse> {
		return api.get<TargetDnsDetailResponse>(`/targets/${encodeURIComponent(targetId)}/dns`);
	},

	async refreshDns(targetId: string): Promise<EnrichmentRefreshResponse> {
		return api.post<EnrichmentRefreshResponse>(
			`/targets/${encodeURIComponent(targetId)}/dns/refresh`
		);
	},

	async refreshWhois(targetId: string): Promise<EnrichmentRefreshResponse> {
		return api.post<EnrichmentRefreshResponse>(
			`/targets/${encodeURIComponent(targetId)}/whois/refresh`
		);
	},

	async refreshBgp(targetId: string): Promise<EnrichmentRefreshResponse> {
		return api.post<EnrichmentRefreshResponse>(
			`/targets/${encodeURIComponent(targetId)}/bgp/refresh`
		);
	},

	async refreshInfostealer(targetId: string): Promise<EnrichmentRefreshResponse> {
		return api.post<EnrichmentRefreshResponse>(
			`/targets/${encodeURIComponent(targetId)}/infostealer/refresh`
		);
	},

	async getInfostealer(targetId: string, scanId: string | null): Promise<InfostealerReport> {
		const query = scanId ? `?scan_id=${encodeURIComponent(scanId)}` : '';
		return api.get<InfostealerReport>(
			`/targets/${encodeURIComponent(targetId)}/infostealer${query}`
		);
	},

	async refreshMobileApps(targetId: string): Promise<EnrichmentRefreshResponse> {
		return api.post<EnrichmentRefreshResponse>(
			`/targets/${encodeURIComponent(targetId)}/mobile-apps/refresh`
		);
	},

	async getMobileApps(targetId: string): Promise<MobileAppsReport> {
		return api.get<MobileAppsReport>(`/targets/${encodeURIComponent(targetId)}/mobile-apps`);
	},

	async getDetail(targetId: string): Promise<TargetDetailRead> {
		return api.get<TargetDetailRead>(`/targets/${encodeURIComponent(targetId)}/detail`);
	},

	async getBgp(targetId: string): Promise<TargetBgpDetailResponse> {
		return api.get<TargetBgpDetailResponse>(`/targets/${encodeURIComponent(targetId)}/bgp`);
	},

	async getSummary(targetId: string, projectId: string): Promise<TargetSummaryRead> {
		return api.get<TargetSummaryRead>(
			`/targets/${encodeURIComponent(targetId)}/summary?project_id=${projectId}`
		);
	},

	async searchAssets(
		targetId: string,
		projectId: string,
		filter: TargetAssetFilter
	): Promise<TargetAssetPage> {
		return api.post<TargetAssetPage>(
			`/targets/${encodeURIComponent(targetId)}/assets?project_id=${projectId}`,
			filter
		);
	}
};
