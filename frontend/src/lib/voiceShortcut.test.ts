import { expect, it, vi } from 'vitest';
import { listenForVoiceShortcut } from './voiceShortcut';

it('waits for the shortcut and detaches exactly once', async () => {
  const open = vi.fn();
  const detach = vi.fn();
  let trigger = () => {};
  const stop = listenForVoiceShortcut(open, async (handler) => {
    trigger = handler;
    return detach;
  });
  await Promise.resolve();
  expect(open).not.toHaveBeenCalled();
  trigger();
  stop();
  stop();
  trigger();
  expect(open).toHaveBeenCalledTimes(1);
  expect(detach).toHaveBeenCalledTimes(1);
});

it('drops events from an unmounted listener while registration finishes', async () => {
  const open = vi.fn();
  const detach = vi.fn();
  const stop = listenForVoiceShortcut(open, async (handler) => {
    await Promise.resolve();
    handler();
    return detach;
  });
  stop();
  await Promise.resolve();
  await Promise.resolve();
  expect(open).not.toHaveBeenCalled();
  expect(detach).toHaveBeenCalledTimes(1);
});
