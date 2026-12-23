/** "Hey Kim" without opening anything: KIM starts with Windows, waits in the
 * tray and listens. Off until the owner turns it on in Voice Mode settings. */
import { invoke } from '@tauri-apps/api/core';
import { disable, enable } from '@tauri-apps/plugin-autostart';

export function wantsHandsFree(): boolean {
  try {
    return JSON.parse(localStorage.getItem('ultron.settings') || '{}').handsFree === true;
  } catch {
    return false;
  }
}

const desktop = { invoke, enable, disable };

export async function setBackgroundListening(on: boolean, app: {
  invoke: (command: string, args?: Record<string, unknown>) => Promise<unknown>;
  enable: () => Promise<unknown>;
  disable: () => Promise<unknown>;
} = desktop): Promise<void> {
  await app.invoke('set_background_listening', { enabled: on });
  await (on ? app.enable() : app.disable());
}

/** Bring the window forward when KIM hears its name. */
export const showKim = () => invoke('show_kim_window');
