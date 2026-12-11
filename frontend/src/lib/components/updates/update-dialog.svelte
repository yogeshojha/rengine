<script lang="ts">
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import * as Dialog from '$lib/components/ui/dialog';
	import { Badge } from '$lib/components/ui/badge';
	import { ScrollArea } from '$lib/components/ui/scroll-area';
	import CodeBlock from '$lib/components/code-block.svelte';
	import SectionHead from '$lib/components/section-head.svelte';
	import ReleaseNotes from './release-notes.svelte';
	import { updates } from '$lib/stores/updates.svelte';
	import { formatShortDate } from '$lib/utilities/dates';
	import { externalHref } from '$lib/utilities/links';
	import { formatCount } from '$lib/utilities/numbers';

	const update = $derived(updates.available);
	const newest = $derived(update?.releases[0] ?? null);
	const unlisted = $derived(update ? update.behind - update.releases.length : 0);

	let contentEl = $state<HTMLElement | null>(null);
</script>

{#if updates.open && update}
	<Dialog.Root
		open
		onOpenChange={(next) => {
			if (!next) updates.hide();
		}}
	>
		<Dialog.Content
			bind:ref={contentEl}
			size="lg"
			tabindex={-1}
			class="grid max-h-[85vh] grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)_auto] gap-0 p-0 outline-none"
			onOpenAutoFocus={(e) => {
				e.preventDefault();
				contentEl?.focus();
			}}
		>
			<Dialog.Header class="border-b px-6 py-4">
				<Dialog.Title>Update available</Dialog.Title>
				<Dialog.Description>
					Installed <span class="font-mono text-foreground">{update.installed}</span>. Latest
					<span class="font-mono text-foreground">{update.latest}</span>{#if newest?.published_at},
						released {formatShortDate(newest.published_at)}{/if}.
				</Dialog.Description>
			</Dialog.Header>

			<ScrollArea class="min-h-0">
				<div class="flex min-w-0 flex-col gap-6 px-6 py-5">
					{#if update.command.length}
						<section class="flex min-w-0 flex-col gap-2.5">
							<SectionHead title="Update" />
							<CodeBlock
								code={update.command.join('\n')}
								lang="shell"
								numbers={false}
								maxLines={0}
							/>
							{#if update.command_note}
								<p class="text-xs leading-5 text-muted-foreground">{update.command_note}</p>
							{/if}
						</section>
					{/if}

					<section class="flex min-w-0 flex-col gap-2.5">
						<SectionHead
							title="Release notes"
							count={update.behind > 1 ? formatCount(update.behind) : null}
						/>
						<div class="flex min-w-0 flex-col divide-y rounded-md border">
							{#each update.releases as release (release.version)}
								<article class="flex min-w-0 flex-col gap-2.5 px-4 py-3">
									<header class="flex flex-wrap items-center gap-x-2 gap-y-1">
										<h4 class="font-mono text-sm leading-5 font-semibold">{release.version}</h4>
										{#if release.published_at}
											<span class="text-xs text-muted-foreground">
												{formatShortDate(release.published_at)}
											</span>
										{/if}
										{#if release.security}
											<Badge variant="warning">Security fixes</Badge>
										{/if}
										<a
											href={externalHref(release.url)}
											target="_blank"
											rel="noopener noreferrer"
											aria-label="Release {release.version} on GitHub"
											class="hit-24 ml-auto inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
										>
											GitHub
											<ExternalLink class="size-3" aria-hidden="true" />
										</a>
									</header>
									{#if release.notes}
										<ReleaseNotes notes={release.notes} />
									{:else}
										<p class="text-sm text-muted-foreground">No release notes</p>
									{/if}
								</article>
							{/each}
						</div>
						{#if unlisted > 0}
							<a
								href={externalHref(update.releases_url)}
								target="_blank"
								rel="noopener noreferrer"
								class="hit-24 inline-flex items-center gap-1 self-start text-xs text-muted-foreground hover:text-foreground"
							>
								{formatCount(unlisted)} earlier {unlisted === 1 ? 'release' : 'releases'}
								<ExternalLink class="size-3" aria-hidden="true" />
							</a>
						{/if}
					</section>
				</div>
			</ScrollArea>

			<Dialog.Footer class="border-t px-6 py-4 sm:justify-start">
				<div class="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-sm">
					<a
						href={externalHref(update.guide_url)}
						target="_blank"
						rel="noopener noreferrer"
						class="hit-24 inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
					>
						Update and roll back
						<ExternalLink class="size-3.5" aria-hidden="true" />
					</a>
					<a
						href={externalHref(update.releases_url)}
						target="_blank"
						rel="noopener noreferrer"
						class="hit-24 inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
					>
						Releases on GitHub
						<ExternalLink class="size-3.5" aria-hidden="true" />
					</a>
				</div>
			</Dialog.Footer>
		</Dialog.Content>
	</Dialog.Root>
{/if}
