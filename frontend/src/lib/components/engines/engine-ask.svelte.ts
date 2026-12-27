import { askApi } from '$lib/api/ask';
import { ApiError } from '$lib/api/client';
import type { EngineDetails } from '$lib/types/ask';

export class EngineAsk {
	text = $state('');
	submitted = $state('');
	details = $state<EngineDetails | null>(null);
	error = $state('');
	request = $state.raw<AbortController | null>(null);
	applied = $state.raw<{ before: string; after: string } | null>(null);

	constructor(
		readonly provider: string,
		readonly model: string
	) {}

	cancel() {
		this.request?.abort();
		this.request = null;
	}

	async suggest() {
		const text = this.text.trim();
		if (!text || this.request || this.submitted === text) return;
		const controller = new AbortController();
		this.request = controller;
		this.error = '';
		try {
			const result = await askApi.engineDetails(
				{ text, provider: this.provider, model: this.model },
				controller.signal
			);
			if (controller.signal.aborted) return;
			this.details = result;
			this.submitted = text;
		} catch (e) {
			if (!controller.signal.aborted)
				this.error = e instanceof ApiError ? e.message : 'No response from Ask. Try again.';
		} finally {
			if (this.request === controller) this.request = null;
		}
	}
}
