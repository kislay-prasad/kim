type Unlisten = () => void;
type Subscribe = (callback: () => void) => Promise<Unlisten>;

async function desktopEvents(callback: () => void) {
  const { listen } = await import('@tauri-apps/api/event');
  return listen('kim-voice-requested', callback);
}

// Cleanup may run before Tauri resolves registration, including during React remounts.
export function listenForVoiceShortcut(openVoice: () => void, subscribe: Subscribe = desktopEvents) {
  let closed = false;
  let detach: Unlisten | undefined;
  void subscribe(() => {
    if (!closed) openVoice();
  }).then((unlisten) => {
    if (closed) unlisten();
    else detach = unlisten;
  }).catch(() => {
    if (!closed) console.warn('KIM voice shortcut unavailable.');
  });
  return () => {
    if (closed) return;
    closed = true;
    detach?.();
  };
}
