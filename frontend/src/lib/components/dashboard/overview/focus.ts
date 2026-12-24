// Programmatically opened dialogs have no Dialog.Trigger for Bits UI to return to.
export function returnFocus() {
	const trigger = document.activeElement;
	return (event: Event) => {
		if (trigger instanceof HTMLElement && trigger.isConnected && trigger !== document.body) {
			event.preventDefault();
			trigger.focus({ preventScroll: true });
		}
	};
}
