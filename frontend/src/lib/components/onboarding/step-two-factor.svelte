<script lang="ts">
	import * as Card from '$lib/components/ui/card/index.js';
	import TwoFactorSetting from '$lib/components/profile/two-factor-setting.svelte';
	import type { StepProps } from '$lib/types/onboarding';

	let { data, next, setFooter }: StepProps = $props();

	$effect(() => {
		setFooter({ onNext: next, nextLabel: 'Continue', canSkip: !data.twoFactorEnabled });
	});
</script>

<Card.Root class="gap-0 overflow-hidden py-0">
	<div class="[&>*:first-child]:border-t-0">
		<TwoFactorSetting onChange={(enabled) => (data.twoFactorEnabled = enabled)} />
	</div>
</Card.Root>
