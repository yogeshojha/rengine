<script lang="ts" module>
	export interface TestResult {
		ok: boolean;
		message: string;
	}
</script>

<script lang="ts">
	import LoadingButton from '$lib/components/loading-button.svelte';
	import CheckStatus from './check-status.svelte';
	import SettingRow from './setting-row.svelte';

	interface Props {
		label?: string;
		action?: string;
		help?: string;
		okLabel?: string;
		result: TestResult | null;
		testing: boolean;
		disabled?: boolean;
		class?: string;
		onTest: () => void;
	}

	let {
		label = 'Connection',
		action = 'Test connection',
		help,
		okLabel = 'Passed',
		result,
		testing,
		disabled = false,
		class: className,
		onTest
	}: Props = $props();
</script>

<SettingRow
	{label}
	help={result?.ok ? result.message : help}
	error={result && !result.ok ? result.message : null}
	class={className}
>
	{#if !testing}
		<CheckStatus
			check={result ? (result.ok ? 'ok' : 'failed') : 'untested'}
			label={result ? (result.ok ? okLabel : 'Failed') : 'Not tested'}
			muted={!result}
		/>
	{/if}
	<LoadingButton
		variant="outline"
		size="sm"
		loading={testing}
		loadingLabel="Testing"
		{disabled}
		onclick={() => onTest()}
	>
		{action}
	</LoadingButton>
</SettingRow>
