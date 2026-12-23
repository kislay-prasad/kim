import { afterEach, describe, expect, it, vi } from 'vitest';
import { setBackgroundListening, wantsHandsFree } from './handsFree';

const store = new Map<string, string>();
vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null });

function desktop() {
  return { invoke: vi.fn(async () => undefined), enable: vi.fn(async () => undefined), disable: vi.fn(async () => undefined) };
}

describe('always listening for Hey Kim', () => {
  afterEach(() => store.clear());

  it('is off until the owner turns it on', () => {
    expect(wantsHandsFree()).toBe(false);
    store.set('ultron.settings', '{broken');
    expect(wantsHandsFree()).toBe(false);
    store.set('ultron.settings', '{"handsFree":true}');
    expect(wantsHandsFree()).toBe(true);
  });

  it('starts KIM with Windows and keeps it in the tray', async () => {
    const d = desktop();
    await setBackgroundListening(true, d);
    expect(d.enable).toHaveBeenCalled();
    expect(d.invoke).toHaveBeenCalledWith('set_background_listening', { enabled: true });
  });

  it('removes both when turned off', async () => {
    const d = desktop();
    await setBackgroundListening(false, d);
    expect(d.disable).toHaveBeenCalled();
    expect(d.enable).not.toHaveBeenCalled();
    expect(d.invoke).toHaveBeenCalledWith('set_background_listening', { enabled: false });
  });
});
