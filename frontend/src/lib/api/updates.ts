import { api } from './client';
import type { Updates } from '$lib/types/updates';

export const updatesApi = {
	get: (): Promise<Updates> => api.get<Updates>('/updates'),
	check: (): Promise<Updates> => api.post<Updates>('/updates/check')
};
