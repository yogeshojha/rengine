<script lang="ts">
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Checkbox } from '$lib/components/ui/checkbox';
	import { Switch } from '$lib/components/ui/switch';
	import Hint from '$lib/components/hint.svelte';
	import NewBadge from '$lib/components/new-badge.svelte';
	import SeverityMark from '$lib/components/scans/results/vulnerabilities/severity-mark.svelte';
	import {
		ACTIONS_BODY,
		ACTIONS_PIN,
		REVEAL,
		columnCell,
		pinTone,
		rowTone,
		type TableColumn
	} from '$lib/components/scans/results/table/columns';
	import { CHECK_LEAD_COLUMNS } from './columns';
	import {
		PROTOCOL_LABELS,
		TEMPLATE_SET_LABELS,
		TemplateOrigin
	} from '$lib/config/vulnerabilities';
	import { stopProp } from '$lib/utilities';
	import { relativeTime } from '$lib/utilities/dates';
	import { formatCount } from '$lib/utilities/numbers';
	import type { VulnTemplateRead } from '$lib/types/vuln-template';

	interface Props {
		template: VulnTemplateRead;
		columns: TableColumn[];
		/** the table carries a selection column */
		selectable?: boolean;
		checked?: boolean;
		fresh?: boolean;
		active?: boolean;
		editable?: boolean;
		onCheck: () => void;
		onOpen: () => void;
		onToggle: (enabled: boolean) => void;
		onRemove: () => void;
	}

	let {
		template,
		columns,
		selectable = false,
		checked = false,
		fresh = false,
		active = false,
		editable = false,
		onCheck,
		onOpen,
		onToggle,
		onRemove
	}: Props = $props();

	const custom = $derived(template.origin === TemplateOrigin.CUSTOM);
	const sets = $derived(template.sets.map((key) => TEMPLATE_SET_LABELS[key] ?? key));
	const protocol = $derived(PROTOCOL_LABELS[template.protocol] ?? template.protocol);
	const cves = $derived(template.cve_ids.filter((cve) => cve !== template.template_id));
</script>

<div
	class="group flex items-start gap-3 border-b px-4 py-3 text-sm transition-colors last:border-b-0 {rowTone(
		active,
		false
	)} {template.enabled ? '' : 'text-muted-foreground'}"
	role="row"
	tabindex="0"
	onclick={onOpen}
	onkeydown={(e) => {
		if (e.target !== e.currentTarget) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			onOpen();
		}
	}}
>
	{#if selectable}
		<!-- svelte-ignore a11y_click_events_have_key_events -->
		<!-- svelte-ignore a11y_interactive_supports_focus -->
		<div role="cell" class="hidden h-5 w-4 shrink-0 items-center sm:flex" onclick={stopProp}>
			{#if custom}
				<Checkbox
					{checked}
					onCheckedChange={onCheck}
					aria-label="Select {template.name}"
					class="transition-opacity {checked ? 'opacity-100' : REVEAL}"
				/>
			{/if}
		</div>
	{/if}

	<div role="cell" class="min-w-0 flex-1 {CHECK_LEAD_COLUMNS[0].width}">
		<div class="flex flex-wrap items-center gap-x-2 gap-y-0.5 leading-5">
			<span class="text-sm font-medium wrap-anywhere">{template.name}</span>
			{#if custom}
				<Badge variant="info" class="h-4 px-1.5 text-2xs">Custom</Badge>
			{/if}
			{#if template.reads_version}
				<Hint text="The version it reads feeds the software CVE match.">
					{#snippet child(props)}
						<span {...props} class="flex h-5 items-center">
							<Badge variant="secondary" class="h-4 px-1.5 text-2xs">Reads version</Badge>
						</span>
					{/snippet}
				</Hint>
			{/if}
			{#if fresh}
				<Hint text="Added {relativeTime(template.created_at)}">
					{#snippet child(props)}
						<span {...props} class="flex h-5 items-center"><NewBadge /></span>
					{/snippet}
				</Hint>
			{/if}
		</div>
		<div class="font-mono text-xs leading-5 wrap-anywhere text-muted-foreground">
			{template.template_id}{#each cves.slice(0, 2) as cve (cve)}<span class="ml-2">{cve}</span
				>{/each}
		</div>
		<div
			class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground sm:hidden"
		>
			<SeverityMark severity={template.severity} />
			{#if sets.length}<span>{sets[0]}</span>{/if}
			<span>{protocol}</span>
		</div>
	</div>

	{#each columns as column (column.key)}
		<div role="cell" class="{columnCell(column)} min-w-0">
			{#if column.key === 'severity'}
				<span class="flex h-5 items-center text-xs">
					<SeverityMark severity={template.severity} />
				</span>
			{:else if column.key === 'set'}
				<div class="min-w-0 text-xs leading-5">
					{sets[0] ?? ''}
					{#if sets.length > 1}
						<Hint text={sets.slice(1).join(', ')}>
							{#snippet child(props)}
								<span {...props} class="text-muted-foreground">+{sets.length - 1}</span>
							{/snippet}
						</Hint>
					{/if}
				</div>
			{:else if column.key === 'protocol'}
				<span class="text-xs leading-5 text-muted-foreground">{protocol}</span>
			{:else if column.key === 'requests'}
				{#if template.requests}
					<span class="text-xs leading-5 tabular-nums">{formatCount(template.requests)}</span>
				{/if}
			{/if}
		</div>
	{/each}

	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_interactive_supports_focus -->
	<div role="cell" class="{ACTIONS_PIN} {pinTone(active, false)}" onclick={stopProp}>
		<div class="{ACTIONS_BODY} gap-1.5">
			{#if custom && editable}
				<Hint text="Delete">
					{#snippet child(props)}
						<Button
							{...props}
							variant="ghost"
							size="icon"
							class="hidden size-7 text-muted-foreground transition-opacity hover:text-destructive {REVEAL} sm:inline-flex"
							aria-label="Delete {template.name}"
							onclick={onRemove}
						>
							<Trash2 class="size-4" />
						</Button>
					{/snippet}
				</Hint>
			{/if}
			<Switch
				checked={template.enabled}
				disabled={!editable}
				onCheckedChange={onToggle}
				aria-label="Enable {template.name}"
			/>
		</div>
	</div>
</div>
