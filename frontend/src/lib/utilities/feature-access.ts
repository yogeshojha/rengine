import {
	FEATURES_GRANTED_BY,
	featureLabel,
	holdsFeature,
	notGranted,
	type Feature
} from '$lib/config/features';

const REFUSAL_SUFFIX = notGranted('');

interface FeatureHolder {
	effective_features?: readonly string[];
}

export type FeatureNeed = Feature | readonly Feature[];

function needs(need: FeatureNeed): readonly Feature[] {
	return typeof need === 'string' ? [need] : need;
}

/** The refusal for the first feature the account lacks, null when it holds them all. */
export function refusalFor(
	user: FeatureHolder | null | undefined,
	need: FeatureNeed
): string | null {
	const missing = needs(need).find((f) => !holdsFeature(user, f));
	return missing ? notGranted(featureLabel(missing)) : null;
}

export function holdsAll(user: FeatureHolder | null | undefined, need: FeatureNeed): boolean {
	return refusalFor(user, need) === null;
}

export function holdsAny(user: FeatureHolder | null | undefined, any: readonly Feature[]): boolean {
	return any.some((f) => holdsFeature(user, f));
}

/** The empty state of a page the account may not open. */
export function deniedPage(
	user: FeatureHolder | null | undefined,
	need: FeatureNeed
): { title: string; description: string } | null {
	const title = refusalFor(user, need);
	return title ? { title, description: FEATURES_GRANTED_BY } : null;
}

/** A 403 the feature gate wrote for the signed-in account. */
export function isFeatureRefusal(status: number, message: string): boolean {
	return (
		status === 403 && message.endsWith(REFUSAL_SUFFIX) && message.length > REFUSAL_SUFFIX.length
	);
}

/** Reloads the account once per refusal until `reset`. */
export function refusalReload(reload: () => Promise<unknown>) {
	const answered = new Set<string>();
	let pending: Promise<unknown> | null = null;
	return {
		refused(detail: string): Promise<unknown> | null {
			if (answered.has(detail)) return null;
			answered.add(detail);
			pending ??= reload().finally(() => (pending = null));
			return pending;
		},
		reset() {
			answered.clear();
		}
	};
}
