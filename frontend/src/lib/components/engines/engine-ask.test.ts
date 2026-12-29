import { describe, expect, it } from 'vitest';
import {
	CHANGES_APPLIED,
	CHANGES_REVERTED,
	historyOf,
	type EngineMessage
} from './engine-ask.svelte';
import { ENGINE_HISTORY_TURNS, MessageRole } from '$lib/config/ask';

const change = { stage: 'port_scan', field: 'enabled', before: false, after: true };

function message(patch: Partial<EngineMessage>): EngineMessage {
	return {
		id: 1,
		role: MessageRole.ASSISTANT,
		text: '',
		changes: [],
		applied: null,
		reverted: false,
		...patch
	};
}

describe('historyOf', () => {
	it('tells the model which changes stand', () => {
		const applied = { before: 'a', after: 'b' };
		expect(
			historyOf([
				message({ role: MessageRole.USER, text: 'enable port scan' }),
				message({ text: 'Port scan is on.', changes: [change], applied }),
				message({ text: '', changes: [change], applied, reverted: true }),
				message({ text: 'Not applied.', changes: [change] })
			])
		).toEqual([
			{ role: 'user', text: 'enable port scan' },
			{ role: 'assistant', text: `Port scan is on.\n${CHANGES_APPLIED}` },
			{ role: 'assistant', text: CHANGES_REVERTED },
			{ role: 'assistant', text: `Not applied.\n${CHANGES_REVERTED}` }
		]);
	});

	it('keeps the newest turns', () => {
		const many = Array.from({ length: ENGINE_HISTORY_TURNS + 4 }, (_, i) =>
			message({ id: i, text: String(i) })
		);
		const kept = historyOf(many);
		expect(kept).toHaveLength(ENGINE_HISTORY_TURNS);
		expect(kept.at(-1)?.text).toBe(String(ENGINE_HISTORY_TURNS + 3));
	});
});
