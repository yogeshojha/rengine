import type { ActionKind } from '$lib/config/connectors';
import type { TableColumn } from '../table/columns';
import type { EndpointFilter, EndpointRead, MergedLeaf, TreeNode } from '$lib/utilities/endpoints';
import type { Connector, ConnectorSpec } from '$lib/types/connector';

export const GUIDE = 'flex h-5 w-4 shrink-0 justify-center me-2.75 before:w-px before:bg-border/70';
export const OUTLINE_ROW_ATTR = 'data-outline-row';
export const LEAF_PAGE = 25;
export const CHILD_PAGE = 50;
export const AUTO_OPEN_ROWS = 40;

export interface Crumb {
	key: string;
	name: string;
}

export const CRUMB_HEIGHT = 32;

export interface OpenBudget {
	enabled: boolean;
	used: number;
	decided: Set<string>;
}

export interface OutlineContext {
	projectId: string;
	scanId: string;
	merged: boolean;
	searching: boolean;
	filter: EndpointFilter;
	columns: TableColumn[];
	terms: string[];
	pad: string;
	expanded: Set<string>;
	budget: OpenBudget;
	focusedKey: string;
	selectedId: string | null;
	checked?: (id: string) => boolean;
	onCheck?: (e: EndpointRead) => void;
	selectBranch?: (node: TreeNode) => void;
	connectors: Connector[];
	catalog: ConnectorSpec[];
	toggle: (key: string) => void;
	openEndpoint: (e: EndpointRead) => void;
	openById: (id: string) => void;
	openMerged: (leaf: MergedLeaf) => void;
	onFilter: (token: string) => void;
	onShowInList: (token: string) => void;
	onHost: (host: string) => void;
	copyBranch: (node: TreeNode) => void;
	copyWordlist: (node: TreeNode) => void;
	verifyBranch?: (node: TreeNode) => void;
	sendBranch?: (node: TreeNode, connectorId: string, kind: ActionKind) => void;
}

export function nodeCost(node: TreeNode): number {
	return Math.min(node.children.length, CHILD_PAGE) + Math.min(node.direct_count, LEAF_PAGE);
}
