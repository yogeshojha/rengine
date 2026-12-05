import { formatCount } from '$lib/utilities/numbers';
import { toast } from 'svelte-sonner';
import { endpointsApi } from '$lib/api/scan-results';
import { writeClipboard } from '$lib/utilities/clipboard';
import { filterToken } from '$lib/utilities/scan-insights';
import type { EndpointFilter, EndpointRead, TreeNode } from '$lib/utilities/endpoints';

const COPY_CAP = 5000;
const COPY_PAGE = 200;

export interface BranchScope {
	projectId: string;
	scanId: string;
	filter: EndpointFilter;
	merged?: boolean;
}

function branchFilter(scope: BranchScope, node: TreeNode): EndpointFilter {
	return {
		...scope.filter,
		host: scope.merged ? (scope.filter.host ?? null) : node.host,
		dir_path: node.kind === 'host' ? null : node.path,
		subtree: true,
		sort: 'path',
		direction: 'asc',
		size: COPY_PAGE,
		page: 1
	};
}

export async function collectRows(
	scope: BranchScope,
	node: TreeNode
): Promise<{ rows: EndpointRead[]; capped: boolean }> {
	const base = branchFilter(scope, node);
	const rows: EndpointRead[] = [];
	for (let page = 1; rows.length < COPY_CAP; page++) {
		const res = await endpointsApi.search(scope.projectId, scope.scanId, { ...base, page });
		rows.push(...res.items);
		if (res.items.length < COPY_PAGE || rows.length >= res.total) break;
	}
	return { rows: rows.slice(0, COPY_CAP), capped: rows.length >= COPY_CAP };
}

async function collectUrls(
	scope: BranchScope,
	node: TreeNode
): Promise<{ urls: string[]; capped: boolean }> {
	const { rows, capped } = await collectRows(scope, node);
	return { urls: [...new Set(rows.map((e) => e.url))].slice(0, COPY_CAP), capped };
}

export async function copyBranch(scope: BranchScope, node: TreeNode) {
	try {
		const { urls, capped } = await collectUrls(scope, node);
		await writeClipboard(urls.join('\n'));
		toast.success(
			capped
				? `Copied the first ${formatCount(urls.length)} URLs`
				: `Copied ${formatCount(urls.length)} ${urls.length === 1 ? 'URL' : 'URLs'}`
		);
	} catch {
		toast.error('URLs not copied');
	}
}

export async function copyWordlist(scope: BranchScope, node: TreeNode) {
	try {
		const { urls, capped } = await collectUrls(scope, node);
		const prefix = node.kind === 'host' || node.kind === 'group' ? '/' : node.path;
		const words = new Set<string>();
		for (const raw of urls) {
			try {
				const path = new URL(raw).pathname;
				const rel = path.startsWith(prefix) ? path.slice(prefix.length) : path.replace(/^\//, '');
				if (rel) words.add(rel);
			} catch {
				// unparsable url
			}
		}
		await writeClipboard([...words].sort().join('\n'));
		toast.success(
			`Copied ${formatCount(words.size)} ${words.size === 1 ? 'path' : 'paths'}${capped ? ` from the first ${formatCount(COPY_CAP)} URLs` : ''}`
		);
	} catch {
		toast.error('Paths not copied');
	}
}

export function hostNode(host: string): TreeNode {
	return {
		key: `${host}/`,
		name: host,
		path: '/',
		host,
		kind: 'host',
		depth: 0,
		direct_count: 0,
		subtree_count: 0,
		child_count: 0,
		hosts: 1,
		status_mix: {},
		class_mix: {},
		sources: [],
		interest: [],
		has_params: false,
		params: 0,
		verified: 0,
		unprobed: 0,
		new_count: 0,
		gone_count: 0,
		anomaly: null,
		archive_only: false,
		glyph: 'folder',
		sample_url: null,
		leaf: null,
		query: filterToken('host', host),
		children: [],
		lazy: false,
		folders: 0,
		top_folders: [],
		chips: [],
		api: 0,
		walled: 0,
		unfiltered_count: 0,
		identity: null
	};
}
