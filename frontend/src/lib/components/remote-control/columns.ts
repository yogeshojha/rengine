export const CHAT_COL = {
	chat: 'min-w-0 flex-1',
	account: 'hidden w-[160px] shrink-0 @xl/chats:block',
	project: 'hidden w-[150px] shrink-0 @3xl/chats:block',
	capabilities: 'w-[112px] shrink-0',
	last: 'hidden w-[180px] shrink-0 @2xl/chats:block',
	actions: 'flex w-8 shrink-0 justify-end'
} as const;

export const CALL_COL = {
	time: 'w-[72px] shrink-0',
	mark: 'w-3 shrink-0',
	command: 'min-w-0 flex-1',
	chat: 'hidden w-[180px] shrink-0 @xl/calls:block',
	duration: 'hidden w-[72px] shrink-0 text-right @md/calls:block'
} as const;
