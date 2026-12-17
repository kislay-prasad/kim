import { afterEach, expect, it, vi } from 'vitest';
import { requestMicrophone, requestsMicOff } from './voiceMicrophone';

afterEach(() => vi.unstubAllGlobals());

function fixture() {
  const tracks = [{ stop: vi.fn() }, { stop: vi.fn() }];
  const stream = { getTracks: () => tracks } as unknown as MediaStream;
  const getUserMedia = vi.fn(async () => stream);
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
  const controller = new AbortController();
  function released() {
    for (const track of tracks) expect(track.stop).toHaveBeenCalledTimes(1);
  }
  return { stream, getUserMedia, controller, released, tracks };
}

it('never asks for permission after cancellation', async () => {
  const { controller, getUserMedia } = fixture();
  controller.abort();
  await requestMicrophone(controller.signal, vi.fn());
  expect(getUserMedia).not.toHaveBeenCalled();
});

it('disposes a late OS grant without touching an audio context', async () => {
  const { controller, released } = fixture();
  const prepare = vi.fn();
  const pending = requestMicrophone(controller.signal, prepare);
  controller.abort();
  await pending;
  expect(prepare).not.toHaveBeenCalled();
  released();
});

it('releases tracks synchronously during audio setup', async () => {
  const { controller, released } = fixture();
  await requestMicrophone(controller.signal, async () => {
    controller.abort();
    released();
    throw new Error('context closed');
  });
  released();
});

it('does not leak streams on an audio initialization error', async () => {
  const { controller, released } = fixture();
  await expect(requestMicrophone(controller.signal, async () => {
    throw new Error('no audio device');
  })).rejects.toThrow('no audio device');
  controller.abort();
  released();
});

it('keeps only the active session until it is stopped', async () => {
  const { controller, stream, tracks, released } = fixture();
  const prepare = vi.fn();
  await requestMicrophone(controller.signal, prepare);
  expect(prepare).toHaveBeenCalledWith(stream);
  expect(tracks[0].stop).not.toHaveBeenCalled();
  controller.abort();
  released();
});

it('matches a whole microphone command without treating a quote as an action', () => {
  expect(requestsMicOff('Hey Kim, stop listening.')).toBe(true);
  expect(requestsMicOff('Turn off the microphone!')).toBe(true);
  expect(requestsMicOff('turn off mic')).toBe(true);
  expect(requestsMicOff('stop')).toBe(false);
  expect(requestsMicOff('write down stop listening')).toBe(false);
  expect(requestsMicOff('stop listening and send a message')).toBe(false);
});
