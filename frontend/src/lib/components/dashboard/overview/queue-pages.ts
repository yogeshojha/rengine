import { dashboardApi } from '$lib/api/dashboard';
import type { DashboardFinding, DashboardRisk, ReviewMark } from '$lib/types/dashboard';
import type { TargetScope } from '$lib/utilities/surface-scope';
import { currentReview, needsReview } from './report';

interface QueuePages {
	groups: DashboardFinding[];
	marks: Record<string, ReviewMark>;
}

interface Request {
	project: string;
	scope: TargetScope;
	risk: DashboardRisk;
	depth: number;
	current: () => boolean;
	append?: QueuePages;
}

// Build the next snapshot off screen so the current drawer survives a refresh.
export async function loadQueuePages({ project, scope, risk, depth, current, append }: Request) {
	const groups = append ? [...append.groups] : [];
	const marks = { ...append?.marks };
	const ids = new Set(groups.map((group) => group.id));
	let pending = false;
	let pageError: 'offline' | 'changed' | null = null;
	while (groups.length < risk.review_groups) {
		let page = risk;
		if (groups.length) {
			try {
				page = await dashboardApi.queue(project, scope, groups.length);
			} catch {
				pageError = 'offline';
				break;
			}
			if (!current()) return;
		}
		const batch = page.queue.filter(needsReview);
		const offset = ids.size;
		for (const group of batch) ids.add(group.id);
		if (
			!batch.length ||
			ids.size !== offset + batch.length ||
			ids.size > risk.review_groups ||
			page.review_groups !== risk.review_groups
		) {
			pageError = 'changed';
			break;
		}
		groups.push(...batch);
		try {
			// The progress endpoint accepts at most 40 finding IDs per request.
			for (let i = 0; i < batch.length; i += 40) {
				const entries = await dashboardApi.reviews(
					project,
					batch.slice(i, i + 40).map((f) => f.id)
				);
				if (!current()) return;
				for (const mark of entries) marks[mark.finding_id] = mark;
			}
		} catch {
			return { groups, marks: null, pageError };
		}
		pending ||= batch.some((f) => !currentReview(f, marks[f.id]));
		if (groups.length >= depth && pending) break;
	}
	return { groups, marks, pageError };
}
