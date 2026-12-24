<script lang="ts">
	import RecordShell from '../record-shell.svelte';
	import MobileAppsChanges from './mobile-apps-changes.svelte';
	import MobileAppsList from './mobile-apps-list.svelte';
	import MobileAppsStats from './mobile-apps-stats.svelte';
	import Hint from '$lib/components/hint.svelte';
	import { MOBILE_APPS_LABEL, SOURCE_NAMES } from '$lib/config/mobile-apps';
	import type { MobileAppsReport } from '$lib/types/mobile-apps';
	import { TaskStatus } from '$lib/types/task-status';
	import { formatCount } from '$lib/utilities/numbers';

	interface Props {
		target: string;
		report: MobileAppsReport | null;
		status: TaskStatus;
		error: string | null;
		loading: boolean;
		unloaded?: string | null;
		refreshing: boolean;
		onRefresh: () => void;
	}

	let {
		target,
		report,
		status,
		error,
		loading,
		unloaded = null,
		refreshing,
		onRefresh
	}: Props = $props();
</script>

<RecordShell
	name={MOBILE_APPS_LABEL}
	{status}
	{error}
	queriedAt={report?.checked_at}
	{refreshing}
	{loading}
	{unloaded}
	plain
	empty={!report || report.total === 0}
	emptyText="No mobile apps"
	{onRefresh}
>
	{#snippet bar()}
		<span class="text-sm">
			<span class="font-medium">{MOBILE_APPS_LABEL}</span>
			{#if report}
				<span class="text-muted-foreground">
					· {target} ·
					<Hint text={SOURCE_NAMES}>
						{#snippet child(props)}
							<span {...props} class="tabular-nums">
								{formatCount(report.hosts_checked - report.hosts_failed)} of
								{formatCount(report.hosts_checked)} hosts answered
							</span>
						{/snippet}
					</Hint>
				</span>
			{/if}
		</span>
	{/snippet}

	{#if report}
		<div class="flex flex-col gap-4">
			<MobileAppsStats {report} />
			{#if report.changes.length}
				<MobileAppsChanges {report} />
			{/if}
			<MobileAppsList {report} />
		</div>
	{/if}
</RecordShell>
