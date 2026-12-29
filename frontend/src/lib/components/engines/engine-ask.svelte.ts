import { askApi } from '$lib/api/ask';
import { ApiError, LONG_REQUEST_TIMEOUT_MS, NO_RESPONSE } from '$lib/api/client';
import { ENGINE_HISTORY_TURNS, MessageRole, StreamEvent } from '$lib/config/ask';
import type { EngineChange, EngineStep, EngineTurn } from '$lib/types/ask';
import type { EngineDraft } from '$lib/utilities/engine-yaml';

export const CHANGES_APPLIED = 'Changes applied to the draft.';
export const CHANGES_REVERTED = 'The person reverted these changes.';

export interface Applied {
	before: string;
	after: string;
}

export interface EngineMessage {
	id: number;
	role: (typeof MessageRole)[keyof typeof MessageRole];
	text: string;
	changes: EngineChange[];
	applied: Applied | null;
	reverted: boolean;
}

export function historyOf(messages: EngineMessage[]): EngineTurn[] {
	return messages.slice(-ENGINE_HISTORY_TURNS).map((m) => {
		const notes = [m.text];
		if (m.changes.length) notes.push(m.reverted || !m.applied ? CHANGES_REVERTED : CHANGES_APPLIED);
		return { role: m.role, text: notes.filter(Boolean).join('\n') };
	});
}

export class EngineAsk {
	messages = $state.raw<EngineMessage[]>([]);
	question = $state('');
	streaming = $state('');
	steps = $state.raw<EngineStep[]>([]);
	error = $state('');
	busy = $derived(Boolean(this.question));
	private request: AbortController | null = null;
	private nextId = 1;

	private add(message: Omit<EngineMessage, 'id'>) {
		this.messages = [...this.messages, { ...message, id: this.nextId++ }];
	}

	update(id: number, patch: Partial<EngineMessage>) {
		this.messages = this.messages.map((m) => (m.id === id ? { ...m, ...patch } : m));
	}

	cancel(): string {
		const text = this.question;
		this.request?.abort();
		this.request = null;
		this.question = '';
		this.streaming = '';
		this.steps = [];
		return text;
	}

	reset() {
		this.cancel();
		this.messages = [];
		this.error = '';
	}

	async send(
		question: string,
		draft: EngineDraft,
		apply: (changes: EngineChange[]) => Applied | null
	): Promise<boolean> {
		const text = question.trim();
		if (!text || this.request) return false;
		const controller = new AbortController();
		const { signal } = controller;
		this.request = controller;
		this.question = text;
		this.streaming = '';
		this.steps = [];
		this.error = '';
		let settled = false;
		const timer = setTimeout(() => controller.abort(), LONG_REQUEST_TIMEOUT_MS);
		try {
			await askApi.engine(
				{
					text,
					draft: {
						name: String(draft.name ?? ''),
						description: draft.description == null ? null : String(draft.description),
						intensity: draft.intensity,
						stages: draft.stages
					},
					history: historyOf(this.messages)
				},
				(frame) => {
					if (signal.aborted || settled) return;
					if (frame.event === StreamEvent.DELTA) {
						this.streaming += frame.data.text;
					} else if (frame.event === StreamEvent.TRACE) {
						this.streaming = '';
						this.steps = [...this.steps, frame.data];
					} else if (frame.event === StreamEvent.ERROR) {
						settled = true;
						this.error = frame.data.message;
					} else if (frame.event === StreamEvent.DONE) {
						settled = true;
						const { changes } = frame.data;
						const applied = changes.length ? apply(changes) : null;
						const base = { changes: [], applied: null, reverted: false };
						this.add({ ...base, role: MessageRole.USER, text });
						this.add({
							...base,
							role: MessageRole.ASSISTANT,
							text: frame.data.text,
							changes,
							applied
						});
					}
				},
				signal
			);
		} catch (e) {
			if (!signal.aborted) this.error = e instanceof ApiError ? e.message : NO_RESPONSE;
		} finally {
			clearTimeout(timer);
			if (this.request === controller) {
				if (!settled) this.error ||= signal.aborted ? '' : 'The answer did not arrive. Ask again.';
				this.request = null;
				this.question = '';
				this.streaming = '';
				this.steps = [];
			}
		}
		return settled && !this.error;
	}
}
