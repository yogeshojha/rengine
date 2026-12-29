<script lang="ts" module>
	import {
		geoOrthographic,
		geoPath,
		geoDistance,
		geoGraticule10,
		type GeoPermissibleObjects
	} from 'd3-geo';
	import { feature } from 'topojson-client';
	import type { Topology } from 'topojson-specification';
	import topology from '$lib/data/land-110m.json';
	import { countryGeo, countryName } from '$lib/config/country-geo';

	const earth = topology as unknown as Topology;
	const land = feature(earth, earth.objects.land) as GeoPermissibleObjects;
	const grid = geoGraticule10();
</script>

<script lang="ts">
	import { onMount } from 'svelte';

	let {
		entries,
		paused,
		hidden,
		onRotate,
		onExpand,
		active,
		hovered = $bindable(),
		onPick,
		onPause,
		view
	}: {
		entries: { code: string; n: number }[];
		paused: boolean;
		hidden: boolean;
		onRotate: () => void;
		onExpand?: () => void;
		active: string | null;
		hovered: string | null;
		onPick?: (code: string) => void;
		onPause: () => void;
		view: { lon: number; lat: number };
	} = $props();
	let canvas: HTMLCanvasElement;
	let unavailable = $state(false);
	type Point = { x: number; y: number; code: string; n: number; r: number };
	let points: Point[] = [];
	let tip = $state<Point | null>(null);
	let hover = false;
	let drag: { x: number; y: number; lon: number; lat: number; moved: boolean } | null = null;
	const spin = $derived(view);
	let redraw = () => {};
	let data = $derived(
		entries.flatMap((d) => {
			const geo = countryGeo(d.code);
			return geo ? [{ ...d, xy: geo.lonLat }] : [];
		})
	);
	const wrap = (n: number) => ((((n + 540) % 360) + 360) % 360) - 180;
	onMount(() => {
		const context = canvas.getContext('2d');
		if (!context) {
			unavailable = true;
			return;
		}
		const ctx = context;
		const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
		const root = document.documentElement;
		let visible = false,
			frame = 0,
			then = 0,
			dirty = true;
		const r = 137,
			c = 160,
			p = geoOrthographic().translate([c, c]).scale(r).precision(0.55),
			draw = geoPath(p, ctx);
		ctx.setTransform(2, 0, 0, 2, 0, 0);
		const paint = (x: number, y: number, rad: number, stops: [number, string][]) => {
			const g = ctx.createRadialGradient(x, y, 0, x, y, rad);
			stops.forEach(([k, s]) => g.addColorStop(k, s));
			return g;
		};
		function palette() {
			const style = getComputedStyle(canvas);
			const token = (name: string) => style.getPropertyValue(name).trim();
			const ink = token('--ink');
			const paper = token('--bg');
			const muted = token('--mut');
			const tint = (color: string, strength: number, base = 'transparent') =>
				`color-mix(in srgb, ${color} ${strength}%, ${base})`;
			return {
				sea: paint(117, 78, 226, [
					[0, token('--soft')],
					[0.65, token('--card')],
					[1, paper]
				]),
				coast: paint(120, 95, 221, [
					[0, tint(muted, 82, paper)],
					[0.55, tint(muted, 56, paper)],
					[1, tint(muted, 32, paper)]
				]),
				shore: tint(ink, 34),
				grid: tint(ink, 15),
				rim: tint(ink, 36),
				orbit: tint(ink, 32),
				farOrbit: tint(ink, 21),
				ring: tint(ink, 48),
				marker: ink,
				outline: paper
			};
		}
		let colors = palette();
		const circle = (x: number, y: number, r: number, col: string | CanvasGradient, line = 0) => {
			ctx.beginPath();
			ctx.arc(x, y, r, 0, 2 * Math.PI);
			if (line) {
				ctx.lineWidth = line;
				ctx.strokeStyle = col;
				ctx.stroke();
			} else {
				ctx.fillStyle = col;
				ctx.fill();
			}
		};
		// Keep both ends inside the circular canvas. The globe occludes the far arc.
		const nearOrbit = new Path2D();
		const farOrbit = new Path2D();
		const orbitRadius = c - 6;
		nearOrbit.ellipse(c, c, orbitRadius, 46, -0.32, 0, Math.PI);
		farOrbit.ellipse(c, c, orbitRadius, 46, -0.32, Math.PI, 2 * Math.PI);

		function drawMap() {
			const { sea, coast } = colors;
			const max = Math.max(1, ...data.map((d) => d.n));
			ctx.clearRect(0, 0, 320, 320);
			p.rotate([-spin.lon, -spin.lat]);
			ctx.lineWidth = 0.9;
			ctx.strokeStyle = colors.farOrbit;
			ctx.stroke(farOrbit);
			circle(c, c, r, sea);
			ctx.beginPath();
			draw(land);
			ctx.fillStyle = coast;
			ctx.fill();
			ctx.lineWidth = 0.6;
			ctx.strokeStyle = colors.shore;
			ctx.stroke();
			ctx.beginPath();
			draw(grid);
			ctx.strokeStyle = colors.grid;
			ctx.lineWidth = 0.55;
			ctx.stroke();
			circle(c, c, r, colors.rim, 1.05);
			ctx.lineWidth = 0.9;
			ctx.strokeStyle = colors.orbit;
			ctx.stroke(nearOrbit);
			points = data
				.filter((d) => geoDistance(d.xy, [spin.lon, spin.lat]) < Math.PI / 2 - 0.018)
				.map((d) => {
					const [x, y] = p(d.xy)!;
					return { ...d, x, y, r: 3.2 + Math.sqrt(d.n / max) * 3.8 };
				});
			const highlighted = tip?.code ?? active;
			for (const a of [...points]
				.reverse()
				.sort((a, b) => Number(a.code === highlighted) - Number(b.code === highlighted))) {
				const hot = highlighted === a.code;
				ctx.globalAlpha = highlighted && !hot ? 0.53 : 1;
				const radius = hot ? a.r + 1.5 : a.r;
				circle(a.x, a.y, radius + 4, hot ? colors.marker : colors.ring, hot ? 1.8 : 0.9);
				circle(a.x, a.y, radius + 1.1, colors.outline);
				circle(a.x, a.y, radius, colors.marker);
				if (hot || a.r > 5) circle(a.x, a.y, radius * 0.45, colors.outline);
				ctx.globalAlpha = 1;
			}
		}
		function wake() {
			if (visible && !hidden && !frame && !document.hidden) frame = requestAnimationFrame(loop);
		}
		function loop(time: number) {
			frame = 0;
			if (!visible || hidden || document.hidden) return;
			const dt = Math.min(66, time - then);
			if (dt < 32) {
				wake();
				return;
			}
			then = time;
			const goal = active ? countryGeo(active)?.lonLat : null;
			if (goal && !drag) {
				const dx = wrap(goal[0] - spin.lon),
					dy = goal[1] - spin.lat;
				const k = motion.matches ? 1 : 1 - Math.exp(-dt / 105);
				if (Math.abs(dx) + Math.abs(dy) > 0.1) {
					spin.lon = wrap(spin.lon + dx * k);
					spin.lat += dy * k;
					dirty = true;
					wake();
				}
			} else if (!paused && !hover && !drag && !motion.matches) {
				spin.lon = wrap(spin.lon + dt * 0.0085);
				dirty = true;
				wake();
			}
			if (dirty) {
				drawMap();
				dirty = false;
			}
		}
		redraw = () => {
			dirty = true;
			wake();
		};
		const observer = new IntersectionObserver(([entry]) => {
			visible = entry.isIntersecting;
			redraw();
		});
		observer.observe(canvas);
		const theme = new MutationObserver(() => {
			colors = palette();
			redraw();
		});
		theme.observe(root, { attributes: true, attributeFilter: ['class'] });
		document.addEventListener('visibilitychange', wake);
		motion.addEventListener('change', wake);
		return () => {
			cancelAnimationFrame(frame);
			theme.disconnect();
			observer.disconnect();
			document.removeEventListener('visibilitychange', wake);
			motion.removeEventListener('change', wake);
		};
	});
	$effect(() => {
		hovered = tip?.code ?? null;
		void active;
		// The expanded globe shares the camera. Repaint on return even while paused.
		void hidden;
		void paused;
		void data;
		redraw();
	});
	function locate(e: PointerEvent) {
		const rect = canvas.getBoundingClientRect(),
			x = ((e.clientX - rect.left) * 320) / rect.width,
			y = ((e.clientY - rect.top) * 320) / rect.height;
		const distance = (d: Point) => Math.hypot(x - d.x, y - d.y);
		return (
			points.filter((d) => distance(d) < 14).sort((a, b) => distance(a) - distance(b))[0] ?? null
		);
	}
	function move(e: PointerEvent) {
		if (!drag) {
			tip = locate(e);
			return;
		}
		const x = e.clientX - drag.x,
			y = e.clientY - drag.y;
		if (Math.hypot(x, y) > 4) drag.moved = true;
		if (!drag.moved) return;
		const gain = 175 / canvas.clientWidth;
		spin.lon = wrap(drag.lon - x * gain);
		spin.lat = Math.max(-72, Math.min(72, drag.lat + y * gain));
		redraw();
	}
	function keydown(e: KeyboardEvent) {
		if (e.altKey || e.ctrlKey || e.metaKey) return;
		if (e.key === 'Enter' && onExpand) {
			e.preventDefault();
			if (!e.repeat) onExpand();
			return;
		}
		if (e.key === ' ') {
			e.preventDefault();
			if (!e.repeat) onPause();
			return;
		}
		if (!e.key.startsWith('Arrow')) return;
		e.preventDefault();
		e.stopPropagation();
		tip = null;
		onRotate();
		spin.lon = wrap(spin.lon + (e.key === 'ArrowLeft' ? -15 : e.key === 'ArrowRight' ? 15 : 0));
		spin.lat = Math.max(
			-72,
			Math.min(72, spin.lat + (e.key === 'ArrowUp' ? 10 : e.key === 'ArrowDown' ? -10 : 0))
		);
		redraw();
	}
</script>

<div class="earth">
	{#if unavailable}<span class="sub">Map unavailable</span>{/if}
	<canvas
		bind:this={canvas}
		hidden={unavailable}
		width="640"
		height="640"
		tabindex="0"
		aria-label={'IP geography. Drag or use arrow keys to rotate. Space toggles rotation.' +
			(onExpand ? ' Enter expands the map.' : '')}
		style:cursor={tip ? 'pointer' : undefined}
		onpointerenter={() => (hover = true)}
		onpointerleave={() => {
			hover = false;
			tip = null;
			redraw();
		}}
		onpointerdown={(e) => {
			if (!e.isPrimary) return;
			canvas.setPointerCapture(e.pointerId);
			tip = null;
			drag = { x: e.clientX, y: e.clientY, lon: spin.lon, lat: spin.lat, moved: false };
		}}
		onpointermove={move}
		onpointerup={(e) => {
			const hit = drag && !drag.moved ? locate(e) : null;
			drag = null;
			hover = e.pointerType !== 'touch';
			redraw();
			if (hit) onPick?.(hit.code);
		}}
		onpointercancel={() => {
			drag = null;
			hover = false;
			redraw();
		}}
		onkeydown={keydown}
	></canvas>
	{#if tip}<span
			class="mapHint"
			style:left={Math.max(27, Math.min(73, tip.x / 3.2)) + '%'}
			style:top={tip.y / 3.2 + '%'}>{countryName(tip.code)} · {tip.n}</span
		>{/if}
</div>
