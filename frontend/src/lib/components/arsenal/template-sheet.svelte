<script lang="ts">
	import { untrack } from 'svelte';
	import { toast } from 'svelte-sonner';
	import Copy from '@lucide/svelte/icons/copy';
	import Lock from '@lucide/svelte/icons/lock';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import * as Sheet from '$lib/components/ui/sheet';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import YamlEditor from '$lib/components/yaml-editor.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';
	import SeverityMark from '$lib/components/scans/results/vulnerabilities/severity-mark.svelte';
	import { vulnTemplatesApi } from '$lib/api/vulnerabilities';
	import { auth } from '$lib/stores/auth.svelte';
	import { writeClipboard } from '$lib/utilities/clipboard';
	import {
		PROTOCOL_LABELS,
		TEMPLATE_ORIGIN_LABELS,
		TemplateOrigin
	} from '$lib/config/vulnerabilities';
	import type { TemplateSource, VulnTemplateRead } from '$lib/types/vuln-template';

	interface Props {
		template: VulnTemplateRead | null;
		creating?: boolean;
		onOpenChange: (open: boolean) => void;
		onSaved: () => void;
	}

	let { template, creating = false, onOpenChange, onSaved }: Props = $props();

	const STARTER = `id: custom-check

info:
  name: Custom template
  severity: medium
  description: Example response match.
  tags: custom

http:
  - method: GET
    path:
      - "{{BaseURL}}/"
    matchers:
      - type: word
        part: body
        words:
          - "example"
`;

	let source = $state<TemplateSource | null>(null);
	let draft = $state('');
	let original = $state('');
	let loading = $state(false);
	let loadSeq = 0;
	let saving = $state(false);
	let error = $state<string | null>(null);
	let confirming = $state(false);
	let contentEl = $state<HTMLElement | null>(null);

	let open = $derived(creating || !!template);
	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	let editable = $derived(isAdmin && (creating || source?.editable === true));
	let dirty = $derived(editable && draft !== original);

	$effect(() => {
		const row = template;
		const isNew = creating;
		untrack(() => {
			const mine = ++loadSeq;
			error = null;
			source = null;
			loading = false;
			if (isNew) {
				draft = STARTER;
				original = STARTER;
				return;
			}
			if (!row) return;
			draft = '';
			original = '';
			void load(row.id, mine);
		});
	});

	async function load(id: string, mine: number) {
		loading = true;
		try {
			const res = await vulnTemplatesApi.source(id);
			if (mine !== loadSeq) return;
			source = res;
			draft = res.content;
			original = res.content;
		} catch {
			if (mine === loadSeq) error = 'Template not loaded.';
		} finally {
			if (mine === loadSeq) loading = false;
		}
	}

	async function save() {
		saving = true;
		error = null;
		try {
			if (creating) {
				const res = await vulnTemplatesApi.upload(
					[{ filename: `${filenameOf(draft)}.yaml`, content: draft }],
					false
				);
				const rejected = res.rejected[0];
				if (rejected) {
					error = rejected.reason;
					return;
				}
				toast.success(`${res.accepted[0]?.name ?? 'Template'} added`);
			} else if (template) {
				const updated = await vulnTemplatesApi.saveSource(template.id, draft);
				toast.success(`${updated.name} saved`);
			}
			original = draft;
			onSaved();
			onOpenChange(false);
		} catch (err) {
			error = err instanceof Error ? err.message : 'Template not saved.';
		} finally {
			saving = false;
		}
	}

	function filenameOf(text: string): string {
		const match = /^id:\s*(\S+)/m.exec(text);
		return (
			(match?.[1] ?? 'custom-check').replace(/[^a-zA-Z0-9-_.]/g, '').slice(0, 60) || 'custom-check'
		);
	}

	function requestClose(next: boolean) {
		if (next || saving) return;
		if (dirty) {
			confirming = true;
			return;
		}
		onOpenChange(false);
	}

	async function copy() {
		if (await writeClipboard(draft)) toast.success('Source copied');
	}
</script>

<Sheet.Root bind:open={() => open, (next) => requestClose(next)}>
	<Sheet.Content
		size="xl"
		bind:ref={contentEl}
		side="right"
		tabindex={-1}
		class="flex flex-col gap-0 p-0 outline-none"
		onOpenAutoFocus={(e) => {
			e.preventDefault();
			contentEl?.focus();
		}}
	>
		<Sheet.Header class="gap-2 border-b px-5 py-4 pr-12">
			<div class="flex items-start gap-2">
				{#if template}
					<span class="flex h-6 shrink-0 items-center">
						<SeverityMark severity={template.severity} showLabel={false} size="md" />
					</span>
				{/if}
				<div class="min-w-0 flex-1">
					<Sheet.Title class="wrap-anywhere">
						{creating ? 'New template' : (template?.name ?? '')}
					</Sheet.Title>
					{#if !creating}
						<Sheet.Description class="mt-0.5 font-mono text-xs wrap-anywhere">
							{source?.path ?? template?.template_id ?? ''}
						</Sheet.Description>
					{/if}
				</div>
			</div>
			{#if template}
				<div class="flex flex-wrap items-center gap-2">
					<Badge
						variant={template.origin === TemplateOrigin.CUSTOM ? 'info' : 'outline'}
						class="font-normal"
					>
						{TEMPLATE_ORIGIN_LABELS[template.origin] ?? template.origin}
					</Badge>
					<Badge variant="outline" class="font-normal">
						{PROTOCOL_LABELS[template.protocol] ?? template.protocol}
					</Badge>
					{#each [...new Set(template.tags)].slice(0, 5) as tag (tag)}
						<Badge variant="outline" class="font-normal">{tag}</Badge>
					{/each}
				</div>
			{/if}
		</Sheet.Header>

		<div class="flex min-h-0 flex-1 flex-col gap-3 px-5 py-4">
			{#if !editable && !loading}
				<div class="flex items-start gap-2 rounded-md border bg-muted/40 px-3 py-2">
					<Lock class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
					<p class="text-xs text-muted-foreground">
						{source?.editable ? 'Editable by administrators.' : 'Official templates are read-only.'}
					</p>
				</div>
			{/if}

			{#if error}
				<div
					class="flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2"
				>
					<TriangleAlert class="mt-0.5 size-3.5 shrink-0 text-destructive" />
					<p class="text-xs wrap-anywhere">{error}</p>
				</div>
			{/if}

			{#if loading}
				<Skeleton class="min-h-0 flex-1" />
			{:else}
				<div class="min-h-0 flex-1 overflow-hidden rounded-md border">
					<YamlEditor
						value={draft}
						readonly={!editable}
						completions={false}
						filename={filenameOf(draft) + '.yaml'}
						onChange={(next) => (draft = next)}
					/>
				</div>
			{/if}
		</div>

		<Sheet.Footer class="flex-row items-center justify-between gap-2 border-t px-5 py-3">
			<Button variant="ghost" size="sm" onclick={copy}>
				<Copy class="size-4" /> Copy
			</Button>
			<div class="flex items-center gap-2">
				<Button variant="outline" size="sm" onclick={() => requestClose(false)}>
					{editable ? 'Cancel' : 'Close'}
				</Button>
				{#if editable}
					<LoadingButton
						size="sm"
						loading={saving}
						loadingLabel="Saving"
						disabled={!dirty && !creating}
						onclick={save}
					>
						{creating ? 'Add template' : 'Save'}
					</LoadingButton>
				{/if}
			</div>
		</Sheet.Footer>
	</Sheet.Content>
</Sheet.Root>

<UnsavedChangesDialog
	open={confirming}
	onOpenChange={(value) => (confirming = value)}
	onConfirm={() => {
		confirming = false;
		onOpenChange(false);
	}}
/>
