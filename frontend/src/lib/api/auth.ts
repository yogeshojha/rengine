import { api } from './client';

export interface User {
	id: string;
	email: string;
	username: string;
	is_active: boolean;
	is_superuser: boolean;
	can_create_projects: boolean;
	project_ids: string[];
	features: string[];
	effective_features: string[];
	created_at: string;
	updated_at: string | null;
}

export interface LoginRequest {
	username: string;
	password: string;
}

export interface LoginResponse {
	mfa_required: boolean;
	mfa_token: string | null;
}

export interface ChangePasswordRequest {
	current_password: string;
	new_password: string;
}

export interface ChangeUsernameRequest {
	new_username: string;
	current_password: string;
}

export interface ChangePasswordResponse {
	message: string;
	user_id: string;
}

export interface ChangeUsernameResponse {
	message: string;
	user_id: string;
	new_username: string;
}

export const authApi = {
	me: (): Promise<User> => {
		return api.get<User>('/auth/me');
	},
	login: (credentials: LoginRequest): Promise<LoginResponse> => {
		return api.post<LoginResponse>('/auth/login', credentials);
	},
	logout: (): Promise<{ message: string }> => {
		return api.post<{ message: string }>('/auth/logout');
	},
	changePassword: (data: ChangePasswordRequest): Promise<ChangePasswordResponse> => {
		return api.post<ChangePasswordResponse>('/auth/change-password', data);
	},
	changeUsername: (data: ChangeUsernameRequest): Promise<ChangeUsernameResponse> => {
		return api.post<ChangeUsernameResponse>('/auth/change-username', data);
	}
};
