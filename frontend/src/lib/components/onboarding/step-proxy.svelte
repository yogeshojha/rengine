<script lang="ts">
	import { Input } from '$lib/components/ui/input';
	import * as Card from '$lib/components/ui/card';
	import { Textarea } from '$lib/components/ui/textarea';
	import * as Select from '$lib/components/ui/select';
	import PasswordField from '$lib/components/password-field.svelte';
	import SettingChoice, { type ChoiceOption } from '$lib/components/settings/setting-choice.svelte';
	import SettingRow from '$lib/components/settings/setting-row.svelte';
	import SettingSection from '$lib/components/settings/setting-section.svelte';
	import SettingTest, { type TestResult } from '$lib/components/settings/setting-test.svelte';
	import { proxiesApi } from '$lib/api/proxies';
	import { PROXY_SCHEMES, PROXY_SCHEME_LABELS, type ProxyEndpoint } from '$lib/types/proxy';
	import type { StepProps } from '$lib/types/onboarding';
	import { PRODUCT_NAME } from '$lib/constants';
	import { plural } from '$lib/utilities/strings';
	import { formatMilliseconds } from '$lib/utilities/format';
	import { toast } from 'svelte-sonner';

	let { data, next, setFooter }: StepProps = $props();

	type ProxyChoice = 'none' | 'single' | 'list';

	let choice = $state<ProxyChoice>('none');
	let busy = $state(false);
	let testing = $state(false);
	let tested = $state<TestResult | null>(null);

	let single = $state<ProxyEndpoint>({
		scheme: PROXY_SCHEMES[0],
		host: '',
		port: 8080,
		username: '',
		password: ''
	});

	let listText = $state('');

	const CHOICES: ChoiceOption<ProxyChoice>[] = [
		{
			value: 'none',
			label: 'No proxy',
			help: 'Scan traffic is sent directly from this instance'
		},
		{ value: 'single', label: 'Single proxy', help: 'Every scan uses the same endpoint' },
		{ value: 'list', label: 'Proxy pool', help: 'Each scan uses one endpoint from the pool' }
	];

	const LIST_PLACEHOLDER =
		'http://user:pass@host:8080\nsocks5://10.0.0.4:1080\nhttps://gate.provider.com:3128';

	const PROXY_URL = new RegExp(
		`^(${PROXY_SCHEMES.join('|')}):\\/\\/(?:([^:@/]+)(?::([^@/]*))?@)?([^:/]+):(\\d+)$`,
		'i'
	);

	function setSinglePort(raw: string) {
		const n = Math.trunc(Number(raw));
		single.port = Number.isFinite(n) && n > 0 ? n : 0;
	}

	function parseLine(line: string): ProxyEndpoint | null {
		const trimmed = line.trim();
		if (!trimmed) return null;
		const m = trimmed.match(PROXY_URL);
		if (!m) return null;
		const [, scheme, user, pass, host, port] = m;
		return {
			scheme: scheme.toLowerCase(),
			host,
			port: Number(port),
			username: user || null,
			password: pass || null
		};
	}

	let parsedList = $derived(
		listText
			.split('\n')
			.map(parseLine)
			.filter((e): e is ProxyEndpoint => e !== null)
	);

	let invalidLines = $derived(
		listText.split('\n').filter((l) => l.trim() !== '' && parseLine(l) === null).length
	);

	let listHelp = $derived.by(() => {
		const parts: string[] = [];
		if (parsedList.length > 0) parts.push(`${plural(parsedList.length, 'endpoint')} parsed`);
		if (invalidLines > 0) parts.push(`${plural(invalidLines, 'line')} not recognized`);
		return parts.length ? parts.join(', ') : 'One per line as scheme://[user:pass@]host:port';
	});

	function buildEndpoints(): ProxyEndpoint[] | null {
		if (choice === 'single') {
			if (!single.host.trim() || !single.port) return null;
			return [
				{
					scheme: single.scheme,
					host: single.host.trim(),
					port: single.port,
					username: single.username?.trim() || null,
					password: single.password || null
				}
			];
		}
		if (choice === 'list') {
			return parsedList.length > 0 ? parsedList : null;
		}
		return null;
	}

	let configured = $derived(choice !== 'none' && buildEndpoints() !== null);

	let savedId = $state<string | null>(null);
	let saved = $state(false);

	$effect(() => {
		void buildEndpoints();
		saved = false;
		tested = null;
	});

	$effect(() => {
		setFooter({
			onNext: handleNext,
			nextLabel: 'Continue',
			nextLoading: busy,
			nextDisabled: testing,
			canSkip: true
		});
	});

	async function persist(endpoints: ProxyEndpoint[], asDefault: boolean): Promise<string> {
		if (!savedId) {
			const created = await proxiesApi.create({
				name: `${data.instanceName || PRODUCT_NAME} Proxy`,
				is_active: true,
				is_default: asDefault,
				endpoints
			});
			savedId = created.id;
		} else {
			if (!saved) await proxiesApi.update(savedId, { endpoints });
			if (asDefault) await proxiesApi.setDefault(savedId);
		}
		saved = true;
		return savedId;
	}

	async function handleTest() {
		const endpoints = choice === 'none' ? null : buildEndpoints();
		if (!endpoints) {
			toast.error('Enter a proxy endpoint');
			return;
		}
		testing = true;
		try {
			const result = await proxiesApi.test(await persist(endpoints, false));
			const took = result.latency_ms != null ? ` in ${formatMilliseconds(result.latency_ms)}` : '';
			tested = result.success
				? { ok: true, message: `Proxy answered${took}` }
				: { ok: false, message: result.message || 'Proxy test failed' };
		} catch (e) {
			tested = { ok: false, message: e instanceof Error ? e.message : 'Proxy test failed' };
		} finally {
			testing = false;
		}
	}

	async function handleNext() {
		const endpoints = choice === 'none' ? null : buildEndpoints();
		busy = true;
		try {
			if (endpoints) {
				await persist(endpoints, true);
				toast.success('Proxy saved as default');
			} else if (savedId) {
				await proxiesApi.remove(savedId);
				savedId = null;
			}
			next();
		} catch (e) {
			toast.error(e instanceof Error ? e.message : 'Proxy not saved');
		} finally {
			busy = false;
		}
	}
</script>

{#snippet testRow()}
	<SettingTest
		okLabel="Reachable"
		help="Saves the proxy and checks reachability"
		result={tested}
		{testing}
		disabled={busy || !configured}
		onTest={handleTest}
	/>
{/snippet}

<Card.Root class="gap-0 overflow-hidden py-0">
	<SettingChoice
		label="Proxy"
		value={choice}
		options={CHOICES}
		disabled={busy}
		onChange={(option) => (choice = option)}
	/>
	{#if choice === 'single'}
		<SettingSection title="Endpoint">
			<SettingRow label="Scheme" for="setup-proxy-scheme">
				<Select.Root
					type="single"
					value={single.scheme}
					onValueChange={(v) => (single.scheme = v || PROXY_SCHEMES[0])}
					disabled={busy}
				>
					<Select.Trigger id="setup-proxy-scheme" size="sm" class="w-60">
						{PROXY_SCHEME_LABELS[single.scheme as keyof typeof PROXY_SCHEME_LABELS]}
					</Select.Trigger>
					<Select.Content>
						{#each PROXY_SCHEMES as s (s)}
							<Select.Item value={s} label={PROXY_SCHEME_LABELS[s]}>
								{PROXY_SCHEME_LABELS[s]}
							</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</SettingRow>
			<SettingRow label="Host" for="setup-proxy-host">
				<Input
					id="setup-proxy-host"
					value={single.host}
					placeholder="gate.provider.com"
					autocomplete="off"
					spellcheck={false}
					class="h-8 w-60 font-mono text-xs"
					disabled={busy}
					oninput={(e) => (single.host = e.currentTarget.value)}
				/>
			</SettingRow>
			<SettingRow label="Port" for="setup-proxy-port">
				<Input
					id="setup-proxy-port"
					type="number"
					min="1"
					max="65535"
					value={single.port || ''}
					placeholder="8080"
					class="h-8 w-60 font-mono text-xs"
					disabled={busy}
					oninput={(e) => setSinglePort(e.currentTarget.value)}
				/>
			</SettingRow>
			<SettingRow label="Username" help="Optional" for="setup-proxy-username">
				<Input
					id="setup-proxy-username"
					value={single.username ?? ''}
					autocomplete="off"
					spellcheck={false}
					class="h-8 w-60 font-mono text-xs"
					disabled={busy}
					oninput={(e) => (single.username = e.currentTarget.value)}
				/>
			</SettingRow>
			<SettingRow label="Password" help="Optional" for="setup-proxy-password">
				<div class="w-60">
					<PasswordField
						id="setup-proxy-password"
						autocomplete="off"
						class="h-8"
						mono
						disabled={busy}
						bind:value={() => single.password ?? '', (v) => (single.password = v)}
					/>
				</div>
			</SettingRow>
			{@render testRow()}
		</SettingSection>
	{:else if choice === 'list'}
		<SettingSection title="Endpoints">
			<div class="flex flex-col gap-2 border-t border-border/60 px-4 py-3">
				<label for="setup-proxy-list" class="text-sm leading-5 font-medium">Proxy URLs</label>
				<Textarea
					id="setup-proxy-list"
					value={listText}
					placeholder={LIST_PLACEHOLDER}
					class="min-h-32 font-mono text-xs"
					spellcheck={false}
					disabled={busy}
					oninput={(e) => (listText = e.currentTarget.value)}
				/>
				<span class="text-xs text-muted-foreground">{listHelp}</span>
			</div>
			{@render testRow()}
		</SettingSection>
	{/if}
</Card.Root>
