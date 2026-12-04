<script lang="ts">
	import { onMount } from 'svelte';
	import { toast } from 'svelte-sonner';
	import EllipsisIcon from '@lucide/svelte/icons/ellipsis';
	import EyeIcon from '@lucide/svelte/icons/eye';
	import EyeOffIcon from '@lucide/svelte/icons/eye-off';
	import PlusIcon from '@lucide/svelte/icons/plus';
	import RotateCwIcon from '@lucide/svelte/icons/rotate-cw';
	import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert';
	import UsersIcon from '@lucide/svelte/icons/users';
	import * as Card from '$lib/components/ui/card/index.js';
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu/index.js';
	import * as Select from '$lib/components/ui/select/index.js';
	import { Badge } from '$lib/components/ui/badge/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { Input } from '$lib/components/ui/input/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { Switch } from '$lib/components/ui/switch/index.js';
	import TableSkeleton from '$lib/components/skeleton/table-skeleton.svelte';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import EmptyState from '$lib/components/empty-state.svelte';
	import FormField from '$lib/components/form-field.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import UnsavedChangesDialog from '$lib/components/unsaved-changes-dialog.svelte';
	import ProjectAccessDialog from './project-access-dialog.svelte';
	import UserAccessKeysDialog from './user-access-keys-dialog.svelte';
	import ProjectChecklist from './project-checklist.svelte';
	import FeatureChecklist from './feature-checklist.svelte';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { capabilitiesStore } from '$lib/stores/capabilities.svelte';
	import { usersApi, type UserAccount } from '$lib/api/users';
	import { auth } from '$lib/stores/auth.svelte';
	import { settingsActions } from '$lib/stores/settings-actions.svelte';
	import { PROJECT_ACCESS_LABELS, projectAccess, ROLE_LABELS, roleLabel } from '$lib/config/users';
	import {
		DEFAULT_FEATURES,
		EVERY_FEATURE_HELD,
		featureGrant,
		grantLabel,
		offeredFeatures,
		sameFeatures,
		type Feature
	} from '$lib/config/features';
	import { formatShortDate } from '$lib/utilities/dates';
	import { DiscardGuard } from '$lib/utilities/discard-guard.svelte';
	import { PROFILE_TAB_LABELS } from '$lib/config/routes';
	import { BODY_ROW, HEAD_ROW, USER_COL, USER_SKELETON } from './columns';

	const ADMIN = 'admin';
	const MEMBER = 'member';

	let users = $state<UserAccount[]>([]);
	let loading = $state(true);
	let loadError = $state<string | null>(null);

	let dialogOpen = $state(false);
	let username = $state('');
	let email = $state('');
	let password = $state('');
	let showPassword = $state(false);
	let role = $state(MEMBER);
	let projectIds = $state<string[]>([]);
	let canCreateProjects = $state(false);
	let features = $state<Feature[]>([...DEFAULT_FEATURES]);
	let saving = $state(false);

	let editingAccess = $state<UserAccount | null>(null);
	let viewingKeys = $state<UserAccount | null>(null);

	let removing = $state<UserAccount | null>(null);
	let deleting = $state(false);

	const isAdmin = $derived(auth.user?.is_superuser ?? false);
	const offered = $derived(offeredFeatures(capabilitiesStore.mode));
	const selfId = $derived(auth.user?.id ?? null);
	const canSave = $derived(!saving && !!username.trim() && !!email.trim() && password.length > 0);
	const dirty = $derived(
		!!username.trim() ||
			!!email.trim() ||
			!!password ||
			role !== MEMBER ||
			projectIds.length > 0 ||
			canCreateProjects ||
			!sameFeatures(features, DEFAULT_FEATURES)
	);
	const guard = new DiscardGuard(
		() => dirty,
		() => (dialogOpen = false)
	);

	async function load() {
		loading = true;
		loadError = null;
		try {
			users = await usersApi.list();
		} catch (e) {
			loadError = e instanceof Error ? e.message : 'Users not loaded';
		} finally {
			loading = false;
		}
	}

	onMount(() => {
		if (isAdmin) void load();
		else loading = false;
	});

	function openAdd() {
		username = '';
		email = '';
		password = '';
		showPassword = false;
		role = MEMBER;
		projectIds = [];
		canCreateProjects = false;
		features = [...DEFAULT_FEATURES];
		dialogOpen = true;
	}

	async function create() {
		if (!canSave) return;
		saving = true;
		try {
			const created = await usersApi.create({
				username: username.trim(),
				email: email.trim(),
				password,
				is_superuser: role === ADMIN,
				can_create_projects: role !== ADMIN && canCreateProjects,
				project_ids: role === ADMIN ? [] : projectIds,
				...(role === ADMIN ? {} : { features })
			});
			users = [...users, created];
			toast.success(`User ${created.username} added`);
			dialogOpen = false;
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'User not added');
		} finally {
			saving = false;
		}
	}

	function replaceUser(updated: UserAccount) {
		users = users.map((u) => (u.id === updated.id ? updated : u));
	}

	async function update(user: UserAccount, patch: { is_active?: boolean; is_superuser?: boolean }) {
		try {
			replaceUser(await usersApi.update(user.id, patch));
			if (patch.is_active !== undefined) {
				toast.success(`User ${user.username} ${patch.is_active ? 'enabled' : 'disabled'}`);
			} else {
				toast.success('Role saved');
			}
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'User not updated');
		}
	}

	async function remove() {
		const user = removing;
		if (!user) return;
		deleting = true;
		try {
			await usersApi.remove(user.id);
			users = users.filter((u) => u.id !== user.id);
			toast.success(`User ${user.username} removed`);
			removing = null;
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'User not removed');
		} finally {
			deleting = false;
		}
	}

	$effect(() => {
		if (!isAdmin) return;
		settingsActions.set(addAction);
		return () => settingsActions.clear(addAction);
	});
</script>

{#snippet addAction()}
	<Button size="sm" onclick={openAdd}>
		<PlusIcon class="size-4" />
		Add user
	</Button>
{/snippet}

{#if !isAdmin}
	<EmptyState compact icon={UsersIcon} title="Users are managed by administrators" />
{:else if loading}
	<Card.Root class="gap-0 overflow-hidden py-0">
		<div class="@container/users w-full">
			<TableSkeleton lead={USER_SKELETON} rows={3} actions={false} />
		</div>
	</Card.Root>
{:else if loadError}
	<EmptyState compact icon={TriangleAlertIcon} title="Users not loaded" description={loadError}>
		<Button variant="outline" size="sm" onclick={load}>
			<RotateCwIcon class="size-3.5" />
			Retry
		</Button>
	</EmptyState>
{:else}
	<Card.Root class="gap-0 overflow-hidden py-0">
		<div class="@container/users w-full" role="table" aria-label="Users">
			<div class={HEAD_ROW} role="row">
				<div class={USER_COL.user} role="columnheader">User</div>
				<div class={USER_COL.role} role="columnheader">Role</div>
				<div class={USER_COL.projects} role="columnheader">Projects</div>
				<div class={USER_COL.features} role="columnheader">Features</div>
				<div class={USER_COL.twoFactor} role="columnheader">Two-factor</div>
				<div class={USER_COL.created} role="columnheader">Added</div>
				<div class={USER_COL.actions} role="columnheader"><span class="sr-only">Actions</span></div>
			</div>
			{#each users as user (user.id)}
				{@const isSelf = user.id === selfId}
				{@const access = projectAccess(user, projectsStore.projects)}
				{@const grant = featureGrant(user, offered)}
				<div class="{BODY_ROW} {user.is_active ? '' : 'text-muted-foreground'}" role="row">
					<div class="{USER_COL.user} flex flex-col" role="cell">
						<span class="flex items-center gap-2 text-sm leading-5 font-medium">
							<span class="wrap-anywhere">{user.username}</span>
							{#if isSelf}
								<Badge variant="secondary" class="h-5 px-1.5 text-2xs">Logged in</Badge>
							{/if}
							{#if !user.is_active}
								<Badge variant="outline" class="h-5 px-1.5 text-2xs">Disabled</Badge>
							{/if}
						</span>
						<span class="text-2xs text-muted-foreground wrap-anywhere">{user.email}</span>
					</div>
					<div class="{USER_COL.role} text-sm" role="cell">{roleLabel(user.is_superuser)}</div>
					<div class={USER_COL.projects} role="cell">
						{#if access.kind === 'all'}
							<span class="text-sm">{PROJECT_ACCESS_LABELS.all}</span>
						{:else if access.kind === 'none'}
							<Badge variant="outline" class="h-5 px-1.5 text-2xs text-muted-foreground">
								{PROJECT_ACCESS_LABELS.none}
							</Badge>
						{:else}
							<span class="flex flex-wrap gap-1">
								{#each access.projects as project (project.id)}
									<Badge variant="secondary" class="h-5 px-1.5 text-2xs">{project.name}</Badge>
								{/each}
							</span>
						{/if}
					</div>
					<div class={USER_COL.features} role="cell">
						{#if grant.kind === 'none'}
							<Badge variant="outline" class="h-5 px-1.5 text-2xs text-muted-foreground">
								{grantLabel(grant)}
							</Badge>
						{:else}
							<span class="text-sm tabular-nums">{grantLabel(grant)}</span>
						{/if}
					</div>
					<div class="{USER_COL.twoFactor} text-sm" role="cell">
						{#if user.totp_enabled}
							On
						{:else}
							<span class="text-muted-foreground">Off</span>
						{/if}
					</div>
					<div class="{USER_COL.created} text-xs text-muted-foreground tabular-nums" role="cell">
						{formatShortDate(user.created_at)}
					</div>
					<div class={USER_COL.actions} role="cell">
						{#if !isSelf}
							<DropdownMenu.Root>
								<DropdownMenu.Trigger>
									{#snippet child({ props })}
										<Button
											{...props}
											variant="ghost"
											size="icon"
											class="size-7"
											aria-label="{user.username} actions"
										>
											<EllipsisIcon class="size-4" />
										</Button>
									{/snippet}
								</DropdownMenu.Trigger>
								<DropdownMenu.Content align="end">
									{#if !user.is_superuser}
										<DropdownMenu.Item onSelect={() => (editingAccess = user)}>
											{PROJECT_ACCESS_LABELS.title}
										</DropdownMenu.Item>
									{/if}
									<DropdownMenu.Item onSelect={() => (viewingKeys = user)}>
										{PROFILE_TAB_LABELS['access-keys']}
									</DropdownMenu.Item>
									<DropdownMenu.Item
										onSelect={() => update(user, { is_superuser: !user.is_superuser })}
									>
										Make {roleLabel(!user.is_superuser).toLowerCase()}
									</DropdownMenu.Item>
									<DropdownMenu.Item onSelect={() => update(user, { is_active: !user.is_active })}>
										{user.is_active ? 'Disable' : 'Enable'}
									</DropdownMenu.Item>
									<DropdownMenu.Separator />
									<DropdownMenu.Item variant="destructive" onSelect={() => (removing = user)}>
										Remove
									</DropdownMenu.Item>
								</DropdownMenu.Content>
							</DropdownMenu.Root>
						{/if}
					</div>
				</div>
			{/each}
		</div>
	</Card.Root>
{/if}

<Dialog.Root
	bind:open={() => dialogOpen, (next) => (next ? (dialogOpen = true) : !saving && guard.close())}
>
	<Dialog.Content class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-lg">
		<Dialog.Header class="border-b px-6 py-4">
			<Dialog.Title>Add user</Dialog.Title>
			<Dialog.Description>The user signs in with this username and password.</Dialog.Description>
		</Dialog.Header>
		<form
			class="flex min-h-0 min-w-0 flex-1 flex-col"
			onsubmit={(e) => {
				e.preventDefault();
				void create();
			}}
		>
			<ScrollArea
				class="min-h-0 flex-1 [&>[data-slot=scroll-area-viewport]]:max-h-[calc(85vh-10rem)]"
			>
				<div class="flex flex-col gap-4 px-6 py-5">
					<FormField label="Username" required>
						{#snippet children({ id })}
							<Input
								{id}
								bind:value={username}
								autocomplete="off"
								maxlength={50}
								disabled={saving}
							/>
						{/snippet}
					</FormField>
					<FormField label="Email" required>
						{#snippet children({ id })}
							<Input {id} type="email" bind:value={email} autocomplete="off" disabled={saving} />
						{/snippet}
					</FormField>
					<FormField label="Password" required>
						{#snippet children({ id })}
							<div class="relative">
								<Input
									{id}
									type={showPassword ? 'text' : 'password'}
									bind:value={password}
									autocomplete="new-password"
									class="pr-10"
									disabled={saving}
								/>
								<Button
									type="button"
									variant="ghost"
									size="icon"
									class="absolute top-1/2 right-1.5 size-7 -translate-y-1/2 text-muted-foreground"
									aria-label={showPassword ? 'Hide password' : 'Show password'}
									aria-pressed={showPassword}
									onclick={() => (showPassword = !showPassword)}
								>
									{#if showPassword}<EyeOffIcon class="size-4" />{:else}<EyeIcon
											class="size-4"
										/>{/if}
								</Button>
							</div>
						{/snippet}
					</FormField>
					<FormField label="Role">
						{#snippet children({ id })}
							<Select.Root type="single" bind:value={role} disabled={saving}>
								<Select.Trigger {id} class="w-full">
									{roleLabel(role === ADMIN)}
								</Select.Trigger>
								<Select.Content>
									<Select.Item value={MEMBER} label={ROLE_LABELS.member}
										>{ROLE_LABELS.member}</Select.Item
									>
									<Select.Item value={ADMIN} label={ROLE_LABELS.admin}
										>{ROLE_LABELS.admin}</Select.Item
									>
								</Select.Content>
							</Select.Root>
						{/snippet}
					</FormField>
					{#if role !== ADMIN}
						<div class="flex flex-col gap-2">
							<span class="text-sm font-medium">Projects</span>
							<ProjectChecklist
								projects={projectsStore.projects}
								bind:selected={projectIds}
								disabled={saving}
							/>
						</div>
						<label
							class="flex cursor-pointer items-center justify-between gap-4 rounded-lg border px-4 py-3"
							for="user-create-projects"
						>
							<span class="text-sm font-medium">{PROJECT_ACCESS_LABELS.create}</span>
							<Switch
								id="user-create-projects"
								bind:checked={canCreateProjects}
								disabled={saving}
							/>
						</label>
						<FeatureChecklist {offered} bind:selected={features} disabled={saving} />
					{:else}
						<p class="text-sm text-muted-foreground">{EVERY_FEATURE_HELD}</p>
					{/if}
				</div>
			</ScrollArea>
			<Dialog.Footer class="border-t px-6 py-4">
				<Button type="button" variant="outline" disabled={saving} onclick={() => guard.close()}>
					Cancel
				</Button>
				<LoadingButton type="submit" loading={saving} loadingLabel="Adding" disabled={!canSave}>
					Add user
				</LoadingButton>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<ProjectAccessDialog
	user={editingAccess}
	onclose={() => (editingAccess = null)}
	onsaved={replaceUser}
/>

<UserAccessKeysDialog user={viewingKeys} onclose={() => (viewingKeys = null)} />

<ConfirmDialog
	open={removing !== null}
	title="Remove user"
	description={removing ? `User ${removing.username} is removed.` : ''}
	confirmLabel="Remove"
	loadingLabel="Removing"
	destructive
	loading={deleting}
	onOpenChange={(open) => {
		if (!open) removing = null;
	}}
	onConfirm={remove}
/>

<UnsavedChangesDialog
	open={guard.asking}
	onOpenChange={(next) => (guard.asking = next)}
	onConfirm={guard.discard}
/>
