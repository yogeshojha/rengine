import type { Feature } from '$lib/config/features';
import { api } from './client';

export interface UserSummary {
	id: string;
	username: string;
}

export interface UserAccount {
	id: string;
	username: string;
	email: string;
	is_active: boolean;
	is_superuser: boolean;
	can_create_projects: boolean;
	project_ids: string[];
	features: string[];
	effective_features: string[];
	totp_enabled: boolean;
	created_at: string;
}

export interface UserAccountCreate {
	username: string;
	email: string;
	password: string;
	is_superuser: boolean;
	can_create_projects: boolean;
	project_ids: string[];
	features?: Feature[];
}

export interface UserAccountUpdate {
	is_active?: boolean;
	is_superuser?: boolean;
	can_create_projects?: boolean;
	features?: Feature[];
}

const cache = new Map<string, Promise<UserSummary>>();

export function forgetUsers(): void {
	cache.clear();
}

export const usersApi = {
	list(): Promise<UserAccount[]> {
		return api.get<UserAccount[]>('/users?limit=500');
	},

	create(data: UserAccountCreate): Promise<UserAccount> {
		return api.post<UserAccount>('/users', data);
	},

	update(userId: string, data: UserAccountUpdate): Promise<UserAccount> {
		return api.patch<UserAccount>(`/users/${encodeURIComponent(userId)}`, data);
	},

	setProjects(userId: string, projectIds: string[]): Promise<UserAccount> {
		return api.put<UserAccount>(`/users/${encodeURIComponent(userId)}/projects`, {
			project_ids: projectIds
		});
	},

	remove(userId: string): Promise<void> {
		return api.delete(`/users/${encodeURIComponent(userId)}`);
	},

	getSummary(userId: string): Promise<UserSummary> {
		const cached = cache.get(userId);
		if (cached) return cached;
		const request = api
			.get<UserSummary>(`/users/${encodeURIComponent(userId)}/summary`)
			.catch((err) => {
				cache.delete(userId);
				throw err;
			});
		cache.set(userId, request);
		return request;
	}
};
