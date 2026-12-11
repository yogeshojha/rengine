<script lang="ts">
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import Settings2Icon from '@lucide/svelte/icons/settings-2';
	import KeyRoundIcon from '@lucide/svelte/icons/key-round';
	import RouteIcon from '@lucide/svelte/icons/route';
	import BellIcon from '@lucide/svelte/icons/bell';
	import CpuIcon from '@lucide/svelte/icons/cpu';
	import UsersIcon from '@lucide/svelte/icons/users';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import PageHeader from '$lib/components/page-header.svelte';
	import SectionTabs from '$lib/components/section-tabs.svelte';
	import {
		ADMIN_SETTINGS,
		ROUTES,
		routeLabels,
		SETTINGS_SECTIONS,
		type SettingsSection
	} from '$lib/config/routes';
	import { auth } from '$lib/stores/auth.svelte';
	import { settingsActions } from '$lib/stores/settings-actions.svelte';
	import type { IconComponent } from '$lib/config/icons';

	let { children } = $props();

	const ICONS: Record<SettingsSection, IconComponent> = {
		general: Settings2Icon,
		'api-keys': KeyRoundIcon,
		proxies: RouteIcon,
		notifications: BellIcon,
		ai: CpuIcon,
		users: UsersIcon
	};

	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	const sections = $derived(
		SETTINGS_SECTIONS.filter((section) => isAdmin || !ADMIN_SETTINGS.includes(section))
	);
	const tabs = $derived(
		sections.map((section) => ({
			value: section,
			label: routeLabels[section],
			icon: ICONS[section]
		}))
	);
	const active = $derived(
		sections.find((section) => page.url.pathname.startsWith(ROUTES.settings(section))) ?? ''
	);
</script>

<div class="flex w-full flex-col gap-6">
	<PageHeader title={routeLabels.settings} description="Instance-wide configuration" />

	<Tabs.Root
		value={active}
		onValueChange={(v) => {
			if (v && v !== active) goto(ROUTES.settings(v as SettingsSection), { keepFocus: true });
		}}
	>
		<SectionTabs {tabs} actions={settingsActions.snippet} />
	</Tabs.Root>

	{@render children()}
</div>
