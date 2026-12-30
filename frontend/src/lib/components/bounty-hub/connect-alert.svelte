<script lang="ts">
	import KeyRoundIcon from '@lucide/svelte/icons/key-round';
	import XIcon from '@lucide/svelte/icons/x';
	import * as Alert from '$lib/components/ui/alert';
	import { Button } from '$lib/components/ui/button';
	import { ROUTES } from '$lib/config/routes';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import type { PlatformCount } from '$lib/types/bounty-program';

	interface Props {
		platforms: PlatformCount[];
	}

	let { platforms }: Props = $props();

	function stored(): string[] {
		try {
			const raw = localStorage.getItem(STORAGE_KEYS.bountyConnectDismissed);
			return raw ? (JSON.parse(raw) as string[]) : [];
		} catch {
			return [];
		}
	}

	let dismissed = $state<string[]>(stored());

	const pending = $derived(
		platforms.filter((p) => p.api_provider && !p.configured && !dismissed.includes(p.platform))
	);
	const names = $derived(
		pending.length > 1
			? `${pending
					.slice(0, -1)
					.map((p) => p.label)
					.join(', ')} and ${pending[pending.length - 1].label}`
			: (pending[0]?.label ?? '')
	);

	function dismiss() {
		dismissed = [...new Set([...dismissed, ...pending.map((p) => p.platform)])];
		try {
			localStorage.setItem(STORAGE_KEYS.bountyConnectDismissed, JSON.stringify(dismissed));
		} catch {
			/* storage unavailable */
		}
	}
</script>

{#if pending.length > 0}
	<Alert.Root class="flex flex-wrap items-center gap-3">
		<KeyRoundIcon class="size-4 shrink-0 translate-y-0 text-muted-foreground" />
		<div class="flex min-w-48 flex-1 flex-col gap-0.5">
			<Alert.Title class="line-clamp-none">{names} not connected</Alert.Title>
			<Alert.Description>
				Public programs use the program feed. Private programs require platform credentials.
			</Alert.Description>
		</div>
		<div class="ml-auto flex shrink-0 items-center gap-1">
			<Button href={ROUTES.settings('api-keys')} size="sm" variant="outline">Add credentials</Button
			>
			<Button variant="ghost" size="icon-sm" onclick={dismiss} aria-label="Dismiss">
				<XIcon class="size-4" />
			</Button>
		</div>
	</Alert.Root>
{/if}
