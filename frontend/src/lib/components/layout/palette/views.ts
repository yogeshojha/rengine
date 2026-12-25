import Bookmark from '@lucide/svelte/icons/bookmark';
import { goto } from '$app/navigation';
import { applyView, viewKey } from '$lib/components/dashboard/overview/views';
import { readViews } from '$lib/utilities/saved-views';
import { scopeToParams } from '$lib/utilities/dashboard-scope';
import { ROUTES } from '$lib/config/routes';
import type { PaletteCommand } from '$lib/config/command-palette';

export function savedCommands(user: string, project: string): PaletteCommand[] {
	if (!user || !project) return [];
	return readViews(viewKey(user, project)).map((view) => ({
		id: 'view:' + view.name,
		label: view.name,
		icon: Bookmark,
		group: 'views',
		hint: 'Dashboard',
		keywords: 'saved view dashboard filters',
		run: () =>
			applyView(view.query, (scope) => {
				const params = scopeToParams(new URLSearchParams(), scope).toString();
				void goto(ROUTES.dashboard + (params ? '?' + params : ''));
			})
	}));
}
