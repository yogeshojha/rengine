<script lang="ts">
	import { roleLabel } from '$lib/config/users';
	import { pageTitle } from '$lib/utilities/page-title';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import {
		PROFILE_TAB_LABELS,
		PROFILE_TABS,
		ROUTES,
		routeLabels,
		type ProfileTab
	} from '$lib/config/routes';
	import { LIMIT_DETAIL, MAX_ACCESS_KEYS } from '$lib/config/access-keys';
	import { Feature, FEATURE_GRANT_LABELS, featureLabels } from '$lib/config/features';
	import { auth } from '$lib/stores/auth.svelte';
	import ChangeUsernameDialog from '$lib/components/profile/change-username-dialog.svelte';
	import ChangePasswordDialog from '$lib/components/profile/change-password-dialog.svelte';
	import TwoFactorSetting from '$lib/components/profile/two-factor-setting.svelte';
	import AccessKeysPanel from '$lib/components/access-keys/access-keys-panel.svelte';
	import SidebarCustomizeDialog from '$lib/components/layout/sidebar-customize-dialog.svelte';
	import { useSidebarNav } from '$lib/components/layout/sidebar-nav.svelte';
	import type { NavGroup } from '$lib/components/layout/nav-main.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import Hint from '$lib/components/hint.svelte';
	import FeaturePage from '$lib/components/feature-page.svelte';
	import { may } from '$lib/utilities/features';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import SectionTabs from '$lib/components/section-tabs.svelte';
	import type { IconComponent } from '$lib/config/icons';
	import UserIcon from '@lucide/svelte/icons/user';
	import KeyRoundIcon from '@lucide/svelte/icons/key-round';
	import BookOpenIcon from '@lucide/svelte/icons/book-open';
	import PlusIcon from '@lucide/svelte/icons/plus';
	import { Button } from '$lib/components/ui/button/index.js';
	import CopyButton from '$lib/components/copy-button.svelte';
	import PageHeader from '$lib/components/page-header.svelte';
	import * as Card from '$lib/components/ui/card/index.js';
	import { formatDate } from '$lib/utilities/dates';

	const TAB_ICONS: Record<ProfileTab, IconComponent> = {
		account: UserIcon,
		'access-keys': KeyRoundIcon
	};
	const TABS = PROFILE_TABS.map((value) => ({
		value,
		label: PROFILE_TAB_LABELS[value],
		icon: TAB_ICONS[value]
	}));

	const tab = $derived.by((): ProfileTab => {
		const asked = page.url.searchParams.get('tab');
		return PROFILE_TABS.find((t) => t === asked) ?? PROFILE_TABS[0];
	});

	let creating = $state(false);
	let keyCount = $state(0);
	let usernameOpen = $state(false);
	let passwordOpen = $state(false);
	let sidebarOpen = $state(false);

	const nav = useSidebarNav();
	const entries = (groups: NavGroup[]) =>
		groups.reduce(
			(n, group) => n + group.items.reduce((m, item) => m + 1 + (item.items?.length ?? 0), 0),
			0
		);
	const hiddenItems = $derived(entries(nav.all) - entries([...nav.main, ...nav.footer]));

	const full = $derived(keyCount >= MAX_ACCESS_KEYS);
	const heldFeatures = $derived(featureLabels(auth.user?.effective_features));

	function show(next: string) {
		const target = PROFILE_TABS.find((t) => t === next);
		if (target && target !== tab)
			void goto(ROUTES.profileTab(target), { replaceState: true, noScroll: true, keepFocus: true });
	}
</script>

<svelte:head><title>{pageTitle(routeLabels.profile)}</title></svelte:head>

{#snippet keyActions()}
	<Button variant="outline" size="sm" href={ROUTES.apiReference}>
		<BookOpenIcon class="size-4" />
		{routeLabels['api-reference']}
	</Button>
	{#if may(Feature.API_ACCESS)}
		<Hint text={full ? LIMIT_DETAIL : null}>
			{#snippet child(props)}
				<span {...props}>
					<Button size="sm" disabled={full} onclick={() => (creating = true)}>
						<PlusIcon class="size-4" />
						New key
					</Button>
				</span>
			{/snippet}
		</Hint>
	{/if}
{/snippet}

{#snippet fact(value: string | null | undefined)}
	<span class="text-sm wrap-anywhere">{value}</span>
{/snippet}

<div class="flex w-full flex-col gap-6">
	<PageHeader title={routeLabels.profile} />

	<Tabs.Root value={tab} onValueChange={(v) => v && show(v)}>
		<SectionTabs tabs={TABS} actions={tab === 'access-keys' ? keyActions : null} />
	</Tabs.Root>

	{#if tab === 'access-keys'}
		<FeaturePage feature={Feature.API_ACCESS}>
			<AccessKeysPanel bind:creating bind:count={keyCount} />
		</FeaturePage>
	{:else}
		<Card.Root class="gap-0 overflow-hidden py-0">
			<SettingSection title="Account">
				<SettingRow label="Username">
					{@render fact(auth.user?.username)}
					<Button variant="outline" size="sm" onclick={() => (usernameOpen = true)}>Change</Button>
				</SettingRow>
				<SettingRow label="Email address">
					{@render fact(auth.user?.email)}
				</SettingRow>
				<SettingRow label="Role">
					{@render fact(roleLabel(auth.user?.is_superuser ?? false))}
				</SettingRow>
				{#if auth.user && !auth.user.is_superuser}
					<SettingRow label="Features" help="Granted by an administrator">
						<span class="max-w-xl text-sm sm:text-right">
							{heldFeatures.length ? heldFeatures.join(', ') : FEATURE_GRANT_LABELS.none}
						</span>
					</SettingRow>
				{/if}
				{#if auth.user?.created_at}
					<SettingRow label="Member since">
						{@render fact(formatDate(auth.user.created_at))}
					</SettingRow>
				{/if}
				<SettingRow label="User ID">
					<span class="font-mono text-xs wrap-anywhere text-muted-foreground">
						{auth.user?.id}
					</span>
					{#if auth.user?.id}
						<CopyButton value={auth.user.id} />
					{/if}
				</SettingRow>
			</SettingSection>

			<SettingSection title="Sign-in">
				<SettingRow label="Password">
					<Button variant="outline" size="sm" onclick={() => (passwordOpen = true)}>Change</Button>
				</SettingRow>
				<TwoFactorSetting />
			</SettingSection>

			<SettingSection title="Interface">
				<SettingRow label="Sidebar" help="Applies to this account in this browser">
					<span class="text-sm text-muted-foreground tabular-nums">
						{#if hiddenItems === 0}
							All items shown
						{:else}
							{hiddenItems} {hiddenItems === 1 ? 'item' : 'items'} hidden
						{/if}
					</span>
					<Button variant="outline" size="sm" onclick={() => (sidebarOpen = true)}>
						Customize
					</Button>
				</SettingRow>
			</SettingSection>
		</Card.Root>
	{/if}
</div>

<ChangeUsernameDialog bind:open={usernameOpen} />
<ChangePasswordDialog bind:open={passwordOpen} />
<SidebarCustomizeDialog bind:open={sidebarOpen} />
