import { afterEach, expect, it, vi } from 'vitest';
import { requestMicrophone, requestsMicOff } from './voiceMicrophone';

afterEach(() => vi.unstubAllGlobals());

function fixture() {
  const tracks = [0, 1].map(() => Object.assign(new EventTarget(), {
    stop: vi.fn(), readyState: 'live', kind: 'audio',
  }));
  const stream = Object.assign(new EventTarget(), {
    getTracks: () => [...tracks],
  }) as unknown as MediaStream;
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
  await requestMicrophone(controller.signal, vi.fn(), vi.fn());
  expect(getUserMedia).not.toHaveBeenCalled();
});

it('disposes a late OS grant without touching an audio context', async () => {
  const { controller, released } = fixture();
  const prepare = vi.fn();
  const pending = requestMicrophone(controller.signal, prepare, vi.fn());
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
  }, vi.fn());
  released();
});

it('does not leak streams on an audio initialization error', async () => {
  const { controller, released } = fixture();
  await expect(requestMicrophone(controller.signal, async () => {
    throw new Error('no audio device');
  }, vi.fn())).rejects.toThrow('no audio device');
  controller.abort();
  released();
});

it('keeps only the active session until it is stopped', async () => {
  const { controller, stream, tracks, released } = fixture();
  const prepare = vi.fn();
  await requestMicrophone(controller.signal, prepare, vi.fn());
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

it('retires the session once on input loss and never asks for a replacement', async () => {
  const { controller, tracks, getUserMedia, released } = fixture();
  const lost = vi.fn(() => controller.abort());
  await requestMicrophone(controller.signal, vi.fn(), lost);
  tracks[0].dispatchEvent(new Event('ended'));
  tracks[1].dispatchEvent(new Event('ended'));
  expect(lost).toHaveBeenCalledTimes(1);
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  released();
});

it('discards a grant that ended before audio setup', async () => {
  const { controller, tracks, released } = fixture();
  tracks[0].readyState = 'ended';
  const prepare = vi.fn();
  const lost = vi.fn();
  await requestMicrophone(controller.signal, prepare, lost);
  expect(prepare).not.toHaveBeenCalled();
  expect(lost).toHaveBeenCalledOnce();
  released();
});

it('stops both removed and replacement tracks on a stream change', async () => {
  const { controller, tracks, stream } = fixture();
  const lost = vi.fn();
  await requestMicrophone(controller.signal, vi.fn(), lost);
  const replacement = Object.assign(new EventTarget(), {
    stop: vi.fn(), readyState: 'live', kind: 'audio',
  });
  const [removed] = tracks.splice(0, 1, replacement);
  stream.dispatchEvent(new Event('removetrack'));
  stream.dispatchEvent(new Event('addtrack'));
  expect(lost).toHaveBeenCalledOnce();
  for (const track of [removed, ...tracks]) expect(track.stop).toHaveBeenCalledOnce();
});

it('invalidates pending audio setup when the device disappears', async () => {
  const { controller, tracks, released } = fixture();
  const lost = vi.fn(() => controller.abort());
  await requestMicrophone(controller.signal, async () => {
    tracks[0].dispatchEvent(new Event('ended'));
    expect(controller.signal.aborted).toBe(true);
    throw new Error('context closed during shutdown');
  }, lost);
  expect(lost).toHaveBeenCalledOnce();
  released();
});

it('ignores late device events after a manual stop', async () => {
  const { controller, tracks, stream, released } = fixture();
  const lost = vi.fn();
  await requestMicrophone(controller.signal, vi.fn(), lost);
  controller.abort();
  tracks[0].dispatchEvent(new Event('ended'));
  stream.dispatchEvent(new Event('removetrack'));
  expect(lost).not.toHaveBeenCalled();
  released();
});

it('rejects an empty grant instead of starting a recorder without input', async () => {
  const { controller, tracks } = fixture();
  tracks.length = 0;
  const prepare = vi.fn();
  const lost = vi.fn();
  await requestMicrophone(controller.signal, prepare, lost);
  expect(prepare).not.toHaveBeenCalled();
  expect(lost).toHaveBeenCalledOnce();
});

it('does not keep listening after an additional track appears', async () => {
  const { controller, tracks, stream, released } = fixture();
  const lost = vi.fn();
  await requestMicrophone(controller.signal, vi.fn(), lost);
  tracks.push(Object.assign(new EventTarget(), {
    stop: vi.fn(), readyState: 'live', kind: 'audio',
  }));
  stream.dispatchEvent(new Event('addtrack'));
  expect(lost).toHaveBeenCalledOnce();
  released();
});
