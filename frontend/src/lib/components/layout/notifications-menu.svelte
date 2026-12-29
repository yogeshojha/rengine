<script lang="ts">
	import { registerCommands } from './palette/context.svelte';
	import * as Popover from '$lib/components/ui/popover/index.js';
	import * as Tabs from '$lib/components/ui/tabs/index.js';
	import * as Dialog from '$lib/components/ui/dialog/index.js';
	import * as Empty from '$lib/components/ui/empty/index.js';
	import * as Tooltip from '$lib/components/ui/tooltip/index.js';
	import { ScrollArea } from '$lib/components/ui/scroll-area/index.js';
	import { Button } from '$lib/components/ui/button/index.js';
	import { mergeProps } from 'bits-ui';
	import { Badge } from '$lib/components/ui/badge/index.js';
	import { Skeleton } from '$lib/components/ui/skeleton/index.js';
	import EmptyState from '$lib/components/empty-state.svelte';
	import LoadingButton from '$lib/components/loading-button.svelte';
	import Bell from '@lucide/svelte/icons/bell';
	import CheckCheck from '@lucide/svelte/icons/check-check';
	import Settings2 from '@lucide/svelte/icons/settings-2';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Inbox from '@lucide/svelte/icons/inbox';
	import ConfirmDialog from '$lib/components/confirm-dialog.svelte';
	import NotificationListItem from '$lib/components/layout/notification-list-item.svelte';
	import NotificationDetailSheet from '$lib/components/layout/notification-detail-sheet.svelte';
	import { beforeNavigate, goto } from '$app/navigation';
	import { toast } from 'svelte-sonner';
	import { projectsStore } from '$lib/stores/projects.svelte';
	import { notificationStore } from '$lib/stores/notifications.svelte';
	import {
		NOTIFICATION_TYPES,
		NOTIFICATION_TYPE_LABELS,
		type Notification,
		type NotificationType
	} from '$lib/types/notification';
	import { getTypeIcon, emptyTypeCounts } from '$lib/utilities/notification-icons';
	import {
		groupByRecency,
		highestSeverity,
		openNotificationUrl,
		UNREAD_BADGE_CLASS
	} from '$lib/utilities/notifications';
	import { ROUTES } from '$lib/config/routes';
	import { auth } from '$lib/stores/auth.svelte';

	type InboxTab = 'unread' | 'all';

	let popoverOpen = $state(false);
	let openedByPointer = false;
	let modalOpen = $state(false);
	let tab = $state<InboxTab>('all');
	let selectedFilter = $state<NotificationType | 'all'>('all');
	let clearAllOpen = $state(false);
	let clearing = $state(false);
	let viewAllLoading = $state(false);
	let detail = $state<Notification | null>(null);
	let detailOpen = $state(false);
	let returnToModal = $state(false);

	const unread = $derived(notificationStore.notifications.filter((n) => !n.is_read));
	const inboxList = $derived(tab === 'unread' ? unread : notificationStore.notifications);
	const inboxGroups = $derived(groupByRecency(inboxList));
	const badgeClass = $derived(UNREAD_BADGE_CLASS[highestSeverity(unread) ?? 'info']);
	const badgeText = $derived(
		notificationStore.unreadCount > 99 ? '99+' : String(notificationStore.unreadCount)
	);

	const filteredNotifications = $derived(
		selectedFilter === 'all'
			? notificationStore.notifications
			: notificationStore.notifications.filter((n) => n.type === selectedFilter)
	);

	const typeCounts = $derived.by(() => {
		const counts = emptyTypeCounts();
		counts.all = notificationStore.notifications.length;
		notificationStore.notifications.forEach((n) => counts[n.type]++);
		return counts;
	});

	const presentTypes = $derived(NOTIFICATION_TYPES.filter((t) => typeCounts[t] > 0));

	$effect(() => {
		if (selectedFilter !== 'all' && !presentTypes.includes(selectedFilter)) {
			selectedFilter = 'all';
		}
	});

	function onPopoverChange(open: boolean) {
		popoverOpen = open;
		if (open) tab = notificationStore.unreadCount > 0 ? 'unread' : 'all';
	}

	beforeNavigate(() => {
		popoverOpen = false;
		modalOpen = false;
		detailOpen = false;
		returnToModal = false;
	});

	const openNotification = (notificationId: string) => {
		const notification = notificationStore.notifications.find((n) => n.id === notificationId);
		if (!notification) return;

		notificationStore.markAsRead(notificationId);

		popoverOpen = false;
		returnToModal = modalOpen;
		modalOpen = false;
		detail = notification;
		detailOpen = true;
	};

	const onDetailOpenChange = (open: boolean) => {
		detailOpen = open;
		if (!open && returnToModal) {
			returnToModal = false;
			modalOpen = true;
		}
	};

	const openDetailTarget = () => {
		const metadata = detail?.notification_metadata;
		detailOpen = false;
		returnToModal = false;
		if (metadata?.url) openNotificationUrl(metadata.url);
	};

	const handleActionClick = (notificationId: string, event: Event) => {
		event.stopPropagation();
		const notification = notificationStore.notifications.find((n) => n.id === notificationId);
		if (!notification) return;

		notificationStore.markAsRead(notificationId);
		popoverOpen = false;
		modalOpen = false;

		const metadata = notification.notification_metadata;
		if (metadata?.url) openNotificationUrl(metadata.url);
	};

	const handleMarkRead = async (id: string, event: Event) => {
		event.stopPropagation();
		if (!(await notificationStore.markAsRead(id))) toast.error('Notification not marked read');
	};

	const handleDeleteNotification = async (id: string, event: Event) => {
		event.stopPropagation();
		try {
			await notificationStore.deleteNotification(id);
		} catch {
			toast.error('Notification not dismissed');
		}
	};

	const handleMarkAllAsRead = async () => {
		try {
			await notificationStore.markAllAsRead();
		} catch {
			toast.error('Notifications not marked read');
		}
	};

	const confirmClearAll = async () => {
		clearing = true;
		try {
			await notificationStore.clearAll();
			clearAllOpen = false;
		} catch {
			toast.error('Notifications not cleared');
		} finally {
			clearing = false;
		}
	};

	const handleViewAll = async () => {
		popoverOpen = false;
		viewAllLoading = true;
		try {
			await notificationStore.loadAllNotifications();
			modalOpen = true;
		} finally {
			viewAllLoading = false;
		}
	};

	registerCommands(() => {
		const n =
			notificationStore.hasLoaded && notificationStore.projectId === projectsStore.activeProject?.id
				? notificationStore.unreadCount
				: 0;
		return [
			{
				id: 'inbox:notifications',
				label: 'Open notifications',
				keywords: 'inbox unread alerts',
				icon: Bell,
				group: 'instance',
				suggest: n ? 50 : 0,
				hint: n ? n + ' unread' : undefined,
				run: handleViewAll
			}
		];
	});
	const openSettings = () => {
		popoverOpen = false;
		goto(ROUTES.settings('notifications'));
	};

	const retryLoad = () => notificationStore.loadNotifications(notificationStore.projectId);
</script>

{#snippet skeletonRows(count: number)}
	<div class="space-y-1 py-1">
		{#each Array(count) as _, i (i)}
			<div class="flex items-start gap-3 px-4 py-2.5">
				<Skeleton class="size-7 rounded-md" />
				<div class="flex-1 space-y-2">
					<Skeleton class="h-3 w-3/4" />
					<Skeleton class="h-3 w-full" />
					<Skeleton class="h-2.5 w-1/4" />
				</div>
			</div>
		{/each}
	</div>
{/snippet}

<Popover.Root open={popoverOpen} onOpenChange={onPopoverChange}>
	<Popover.Trigger>
		{#snippet child({ props })}
			<Button
				{...mergeProps(
					{
						onpointerdown: () => (openedByPointer = true),
						onkeydown: () => (openedByPointer = false)
					},
					props
				)}
				variant="ghost"
				size="icon"
				class="relative"
				aria-label={notificationStore.unreadCount > 0
					? `Notifications, ${notificationStore.unreadCount} unread`
					: 'Notifications'}
			>
				<Bell class="size-4" />
				{#if notificationStore.unreadCount > 0}
					<span
						class="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-2xs leading-none font-semibold tabular-nums ring-2 ring-background {badgeClass}"
					>
						{badgeText}
					</span>
				{/if}
			</Button>
		{/snippet}
	</Popover.Trigger>
	<Popover.Content
		align="end"
		sideOffset={8}
		onOpenAutoFocus={(e) => {
			if (openedByPointer) e.preventDefault();
		}}
		class="w-[min(24rem,calc(100vw-1rem))] overflow-hidden p-0"
	>
		<div class="flex items-center justify-between gap-2 px-4 pt-3 pb-2">
			<div class="flex items-center gap-2">
				<span class="text-sm font-semibold">Notifications</span>
				{#if notificationStore.unreadCount > 0}
					<Badge variant="info" class="h-5 px-1.5 text-2xs tabular-nums">
						{notificationStore.unreadCount} new
					</Badge>
				{/if}
			</div>
			<div class="flex items-center">
				<Tooltip.Root>
					<Tooltip.Trigger>
						{#snippet child({ props })}
							<Button
								{...props}
								variant="ghost"
								size="icon-sm"
								class="size-7 text-muted-foreground hover:text-foreground"
								disabled={notificationStore.unreadCount === 0}
								onclick={handleMarkAllAsRead}
								aria-label="Mark all as read"
							>
								<CheckCheck class="size-3.5" />
							</Button>
						{/snippet}
					</Tooltip.Trigger>
					<Tooltip.Content side="bottom">Mark all as read</Tooltip.Content>
				</Tooltip.Root>
				{#if auth.user?.is_superuser}
					<Tooltip.Root>
						<Tooltip.Trigger>
							{#snippet child({ props })}
								<Button
									{...props}
									variant="ghost"
									size="icon-sm"
									class="size-7 text-muted-foreground hover:text-foreground"
									onclick={openSettings}
									aria-label="Notification settings"
								>
									<Settings2 class="size-3.5" />
								</Button>
							{/snippet}
						</Tooltip.Trigger>
						<Tooltip.Content side="bottom">Notification settings</Tooltip.Content>
					</Tooltip.Root>
				{/if}
			</div>
		</div>

		<Tabs.Root value={tab} onValueChange={(v) => (tab = v as InboxTab)} class="gap-0">
			<Tabs.List class="mx-4 mb-1 grid h-8 w-auto grid-cols-2">
				<Tabs.Trigger value="unread" class="text-xs">
					Unread
					{#if notificationStore.unreadCount > 0}
						<span class="text-2xs text-muted-foreground tabular-nums">
							{notificationStore.unreadCount}
						</span>
					{/if}
				</Tabs.Trigger>
				<Tabs.Trigger value="all" class="text-xs">
					All
					<span class="text-2xs text-muted-foreground tabular-nums">
						{notificationStore.totalCount}
					</span>
				</Tabs.Trigger>
			</Tabs.List>
		</Tabs.Root>

		<ScrollArea class="border-t [&_[data-slot=scroll-area-viewport]]:max-h-[min(60vh,26rem)]">
			{#if notificationStore.isLoading && !notificationStore.hasLoaded}
				{@render skeletonRows(4)}
			{:else if notificationStore.error}
				<Empty.Root class="h-64 border-none">
					<Empty.Header>
						<Empty.Media variant="icon">
							<TriangleAlert class="text-destructive" />
						</Empty.Media>
						<Empty.Title class="text-sm">Notifications did not load</Empty.Title>
					</Empty.Header>
					<Empty.Content>
						<Button variant="outline" size="sm" onclick={retryLoad}>Retry</Button>
					</Empty.Content>
				</Empty.Root>
			{:else if inboxList.length === 0}
				<Empty.Root class="h-64 border-none">
					<Empty.Header>
						<Empty.Media variant="icon">
							{#if tab === 'unread'}
								<CheckCheck class="text-success" />
							{:else}
								<Inbox class="text-muted-foreground" />
							{/if}
						</Empty.Media>
						<Empty.Title class="text-sm">
							{tab === 'unread' ? 'No unread notifications' : 'No notifications'}
						</Empty.Title>
					</Empty.Header>
				</Empty.Root>
			{:else}
				<div class="pb-1">
					{#each inboxGroups as group (group.label)}
						<div
							class="sticky top-0 z-10 bg-popover/95 px-4 pt-2.5 pb-1 text-2xs font-semibold tracking-wide text-muted-foreground uppercase backdrop-blur"
						>
							{group.label}
						</div>
						{#each group.items as notification (notification.id)}
							<NotificationListItem
								{notification}
								variant="compact"
								onSelect={openNotification}
								onAction={handleActionClick}
								onDelete={handleDeleteNotification}
								onMarkRead={handleMarkRead}
							/>
						{/each}
					{/each}
				</div>
			{/if}
		</ScrollArea>

		<div
			class="relative z-10 flex items-center justify-between gap-2 border-t bg-muted/40 px-3 py-2"
		>
			<Button
				variant="ghost"
				size="sm"
				class="h-7 px-2 text-xs text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
				disabled={notificationStore.notifications.length === 0}
				onclick={() => (clearAllOpen = true)}
			>
				<Trash2 class="size-3" />
				Clear all
			</Button>
			<LoadingButton
				variant="secondary"
				size="sm"
				class="h-7 px-2.5 text-xs"
				loading={viewAllLoading}
				loadingLabel="Loading"
				onclick={handleViewAll}
			>
				View all
				<ArrowRight class="size-3" />
			</LoadingButton>
		</div>
	</Popover.Content>
</Popover.Root>

<Dialog.Root bind:open={modalOpen}>
	<Dialog.Content
		size="xl"
		class="grid max-h-[85vh] grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] gap-0 overflow-hidden p-0"
	>
		<Dialog.Header class="border-b px-6 py-4 pr-12">
			<div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
				<div class="min-w-0">
					<Dialog.Title>All notifications</Dialog.Title>
					<Dialog.Description>
						{notificationStore.totalCount} total
						{#if notificationStore.unreadCount > 0}
							· {notificationStore.unreadCount} unread
						{/if}
					</Dialog.Description>
				</div>
				<div class="flex items-center gap-2">
					{#if notificationStore.unreadCount > 0}
						<Button variant="outline" size="sm" onclick={handleMarkAllAsRead}>
							<CheckCheck class="size-3.5" />
							Mark all as read
						</Button>
					{/if}
					{#if notificationStore.notifications.length > 0}
						<Button
							variant="outline"
							size="sm"
							class="text-destructive hover:text-destructive"
							onclick={() => (clearAllOpen = true)}
						>
							<Trash2 class="size-3.5" />
							Clear all
						</Button>
					{/if}
				</div>
			</div>
		</Dialog.Header>

		<Tabs.Root
			value={selectedFilter}
			onValueChange={(v) => (selectedFilter = v as NotificationType | 'all')}
			class="grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] gap-0 overflow-hidden"
		>
			<div class="border-b px-6 py-3">
				<Tabs.List class="flex h-auto w-full flex-wrap justify-start gap-1">
					<Tabs.Trigger value="all" class="flex-none text-xs">
						All
						<span class="text-2xs text-muted-foreground tabular-nums">
							{typeCounts.all}
						</span>
					</Tabs.Trigger>
					{#each presentTypes as type (type)}
						{@const TypeIcon = getTypeIcon(type)}
						<Tabs.Trigger value={type} class="flex-none text-xs">
							<TypeIcon class="size-3" />
							{NOTIFICATION_TYPE_LABELS[type]}
							<span class="text-2xs text-muted-foreground tabular-nums">
								{typeCounts[type]}
							</span>
						</Tabs.Trigger>
					{/each}
				</Tabs.List>
			</div>

			<ScrollArea class="min-h-0">
				<div class="px-6 py-5">
					{#if notificationStore.isLoading}
						<div class="space-y-2">
							{#each Array(5) as _, i (i)}
								<div class="flex items-start gap-3 rounded-lg border p-4">
									<Skeleton class="size-8 rounded-md" />
									<div class="flex-1 space-y-2">
										<Skeleton class="h-4 w-1/2" />
										<Skeleton class="h-4 w-full" />
										<Skeleton class="h-3 w-1/4" />
									</div>
								</div>
							{/each}
						</div>
					{:else if notificationStore.error}
						<EmptyState compact icon={TriangleAlert} title="Notifications did not load">
							<Button
								variant="outline"
								size="sm"
								onclick={() => notificationStore.loadAllNotifications()}>Retry</Button
							>
						</EmptyState>
					{:else if filteredNotifications.length === 0}
						<EmptyState
							compact
							icon={Inbox}
							title={selectedFilter === 'all'
								? 'No notifications'
								: `No ${NOTIFICATION_TYPE_LABELS[selectedFilter].toLowerCase()} notifications`}
						/>
					{:else}
						<div class="space-y-2">
							{#each filteredNotifications as notification (notification.id)}
								<NotificationListItem
									{notification}
									variant="full"
									onSelect={openNotification}
									onAction={handleActionClick}
									onDelete={handleDeleteNotification}
									onMarkRead={handleMarkRead}
								/>
							{/each}
						</div>
					{/if}
				</div>
			</ScrollArea>
		</Tabs.Root>
	</Dialog.Content>
</Dialog.Root>

<NotificationDetailSheet
	notification={detail}
	open={detailOpen}
	onOpenChange={onDetailOpenChange}
	onOpen={openDetailTarget}
/>

<ConfirmDialog
	destructive
	bind:open={clearAllOpen}
	title="Clear all notifications"
	description={notificationStore.totalCount === 1
		? '1 notification is removed from this list.'
		: `${notificationStore.totalCount} notifications are removed from this list.`}
	confirmLabel="Clear all"
	loadingLabel="Clearing"
	loading={clearing}
	onOpenChange={(o) => (clearAllOpen = o)}
	onConfirm={confirmClearAll}
/>
