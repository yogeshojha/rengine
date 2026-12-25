<script lang="ts">
	import { onMount } from 'svelte';
	import { prefersReducedMotion } from 'svelte/motion';
	import { mode } from 'mode-watcher';
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import { Button } from '$lib/components/ui/button';
	import Hint from '$lib/components/hint.svelte';
	import { STORAGE_KEYS } from '$lib/config/storage-keys';
	import { readStored, writeStored } from '$lib/utilities/storage';

	let { compact = false }: { compact?: boolean } = $props();
	let surface: HTMLDivElement;
	let paused = $derived(
		prefersReducedMotion.current || readStored(STORAGE_KEYS.askWavesPaused) === '1'
	);
	let visible = $state(true);
	let visibility: DocumentVisibilityState = $state('visible');
	let label = $derived(paused ? 'Play waves' : 'Pause waves');

	function toggleWaves() {
		paused = !paused;
		writeStored(STORAGE_KEYS.askWavesPaused, paused ? '1' : '0');
	}

	onMount(() => {
		const observer = new IntersectionObserver(([entry]) => (visible = entry.isIntersecting));
		observer.observe(surface);
		return () => observer.disconnect();
	});

	// Project a row of dots onto the same ridges as the brighter markers.
	function point(x: number, depth: number, far: boolean) {
		const ridge = (center: number, width: number, peak: number, falloff: number) =>
			Math.exp(-(((x - center) / width) ** 2) - (depth - peak) ** 2 * falloff);
		if (far) {
			return {
				x: x + 50 * depth,
				y:
					150 +
					depth * 76 -
					72 * ridge(316 - 93 * depth, 105, 0.14, 3.2) -
					89 * ridge(504 + 52 * depth, 98, 0.4, 3.1) +
					10 * Math.sin(x / 64 - depth * 2.5)
			};
		}
		return {
			x: x + 31 * (depth - 0.35) + 12 * Math.sin(depth * 3.5 + x / 67),
			y:
				148 +
				depth * 82 -
				108 * ridge(438 - 65 * depth, 89, 0.23, 2.45) -
				66 * ridge(199 + 48 * depth, 81, 0.55, 2.65) -
				69 * ridge(642 - 68 * depth, 91, 0.52, 3.5) +
				14 * Math.sin(x / 55 + depth * 3.3)
		};
	}

	const layers = [
		{ far: true, markers: [[322, 0.04]] },
		{
			far: false,
			markers: [
				[235, 0.46],
				[414, 0.32],
				[528, 0.43],
				[344, 0.64]
			]
		}
	];
	const width = 700;
	const height = 210;

	// Rasterize once per theme. CSS moves each complete layer.
	function paint(canvas: HTMLCanvasElement, far: boolean) {
		const ctx = canvas.getContext('2d');
		if (!ctx) return;
		const scale = canvas.clientWidth < width / 2 ? 1 : 2;
		canvas.width = width * scale;
		canvas.height = height * scale;
		ctx.scale(scale, scale);
		ctx.fillStyle = getComputedStyle(canvas).color;
		const rows = far ? 18 : 36;
		for (let row = 0; row < rows; row++) {
			const depth = row / (rows - 1);
			for (let x = 1; x < width; x += far ? 8 : 6) {
				const p = point(x, depth, far);
				const fade = Math.sin((Math.PI * x) / width) ** 1.6;
				ctx.globalAlpha =
					fade *
					(far
						? 0.3 * (1 - depth) ** 1.4
						: 0.29 + 0.48 * (1 - depth) + 0.15 * Math.sin(12 * depth + x / 60));
				ctx.beginPath();
				ctx.arc(p.x, p.y, far ? 0.88 : 0.85 + 0.23 * depth, 0, 2 * Math.PI);
				ctx.fill();
			}
		}
	}
</script>

<svelte:document bind:visibilityState={visibility} />

<div
	bind:this={surface}
	class="surface pointer-events-none absolute -z-10 text-primary"
	class:compact
	class:still={paused || !visible || visibility !== 'visible'}
	aria-hidden="true"
>
	{#each layers as layer (layer.far)}
		<div class="wave" class:far={layer.far}>
			{#key mode.current}
				<canvas use:paint={layer.far}></canvas>
			{/key}
			{#each layer.markers as [x, depth], i (x)}
				{@const p = point(x, depth, layer.far)}
				<span
					class="node"
					style:left="{(p.x / width) * 100}%"
					style:top="{(p.y / height) * 100}%"
					style:animation-delay="-{layer.far ? 2.7 : i * 1.8}s"
				></span>
			{/each}
		</div>
	{/each}
</div>
<Hint text={label}>
	{#snippet child(props)}
		<Button
			{...props}
			variant="ghost"
			size="icon-sm"
			class={compact
				? 'absolute top-1 right-1 size-7 text-muted-foreground'
				: 'absolute -top-8 right-0 text-muted-foreground sm:top-0'}
			aria-label={label}
			onclick={toggleWaves}
		>
			{#if paused}<Play class="size-3.5" />{:else}<Pause class="size-3.5" />{/if}
		</Button>
	{/snippet}
</Hint>

<style>
	.surface {
		right: -11%;
		top: -66px;
		width: 78%;
		height: 211px;
	}
	.wave,
	canvas {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
	}
	.wave {
		transform-origin: 55% 85%;
		animation: near 28s ease-in-out -7s infinite;
	}
	.far {
		animation: far 36s ease-in-out -9s infinite;
	}
	@keyframes near {
		0%,
		100% {
			transform: translate(-3.7%, 2.5%) skewX(-3deg) scaleY(0.93);
		}
		50% {
			transform: translate(3.7%, -2.5%) skewX(3deg) scaleY(1.07);
		}
	}
	@keyframes far {
		0%,
		100% {
			transform: translate(5%, -4%) skewX(5deg) scaleY(1.07);
		}
		50% {
			transform: translate(-5%, 4%) skewX(-5deg) scaleY(0.96);
		}
	}
	.node {
		position: absolute;
		width: 0.86%;
		aspect-ratio: 1;
		border-radius: 50%;
		transform: translate(-50%, -50%);
		background: currentColor;
		box-shadow:
			0 0 0 5px color-mix(in srgb, currentColor 18%, transparent),
			0 0 0 11px color-mix(in srgb, currentColor 7%, transparent);
		animation: signal 7s ease-in-out infinite;
	}
	.far .node {
		width: 0.61%;
		animation-duration: 9s;
	}
	@keyframes signal {
		0%,
		100% {
			opacity: 0.43;
		}
		50% {
			opacity: 1;
		}
	}
	.still .wave,
	.still .node {
		animation-play-state: paused;
	}
	@media (max-width: 750px) {
		.surface {
			top: -46px;
			right: -25%;
			width: 80%;
			height: 160px;
			opacity: 0.65;
			mask-image: linear-gradient(black 36%, transparent 77%);
		}
		.node {
			box-shadow: 0 0 0 3px color-mix(in srgb, currentColor 15%, transparent);
		}
	}
	.surface.compact {
		top: -12px;
		right: -7%;
		width: 62%;
		height: 105px;
		mask-image:
			linear-gradient(to right, transparent, black 42%), linear-gradient(black 52%, transparent 88%);
		mask-composite: intersect;
	}
	.compact .node {
		box-shadow: 0 0 0 3px color-mix(in srgb, currentColor 14%, transparent);
	}
</style>
