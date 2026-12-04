import { holdsFeature, type Feature } from '$lib/config/features';
import { auth } from '$lib/stores/auth.svelte';
import { deniedPage, holdsAny, refusalFor, type FeatureNeed } from '$lib/utilities/feature-access';

export function may(feature: Feature): boolean {
	return holdsFeature(auth.user, feature);
}

export function mayAny(any: readonly Feature[]): boolean {
	return holdsAny(auth.user, any);
}

export function refusal(need: FeatureNeed): string | null {
	return refusalFor(auth.user, need);
}

export function denied(need: FeatureNeed): { title: string; description: string } | null {
	return deniedPage(auth.user, need);
}
