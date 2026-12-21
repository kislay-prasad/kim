import { afterEach, expect, it, vi } from 'vitest';
import { OrderedSpeech } from './orderedSpeech';
import { PreviewPlayback } from './voiceSession';

afterEach(() => vi.useRealTimers());

function gate() {
  let release!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  return { release, wait };
}

it('prefetches just the next sentence and keeps long replies in order', async () => {
  vi.useFakeTimers();
  const audio = gate();
  const prepare = vi.fn(async (text: string) => text);
  const play = vi.fn(async (text: string) => { if (text === '0') await audio.wait; });
  const queue = new OrderedSpeech(new AbortController().signal, prepare, play);
  for (let i = 0; i < 100; i++) queue.add(String(i));
  const done = queue.finish();
  await vi.advanceTimersByTimeAsync(0);
  expect(prepare).toHaveBeenCalledTimes(2);
  expect(play).toHaveBeenCalledTimes(1);
  audio.release();
  expect(await done).toBe(true);
  expect(play.mock.calls.flat()).toEqual(Array.from({ length: 100 }, (_, i) => String(i)));
});

it('runs only one synthesis at a time and never plays cancelled audio', async () => {
  vi.useFakeTimers();
  const controller = new AbortController();
  const synthesis = gate();
  const prepare = vi.fn(async (text: string, signal: AbortSignal) => {
    await synthesis.wait;
    expect(signal.aborted).toBe(true);
    return text;
  });
  const play = vi.fn();
  const queue = new OrderedSpeech(controller.signal, prepare, play);
  queue.add('one');
  queue.add('two');
  await vi.advanceTimersByTimeAsync(0);
  expect(prepare).toHaveBeenCalledTimes(1);
  controller.abort();
  expect(await queue.finish()).toBe(false);
  synthesis.release();
  await vi.advanceTimersByTimeAsync(0);
  expect(prepare).toHaveBeenCalledTimes(1);
  expect(play).not.toHaveBeenCalled();
});

it.each(['prepare', 'play', 'stall'])('withholds approval after a %s failure and recovers on a new turn', async (failure) => {
  vi.useFakeTimers();
  const playback = new PreviewPlayback();
  const played: string[] = [];
  const queue = new OrderedSpeech(new AbortController().signal, async (text) => {
    if (text === 'amount') {
      if (failure === 'prepare') throw new Error();
      if (failure === 'stall') await new Promise(() => {});
    }
    return text;
  }, async (text) => {
    if (text === 'amount' && failure === 'play') throw new Error();
    played.push(text);
    playback.played();
  });
  for (const text of ['review', 'amount', 'confirm']) {
    playback.schedule();
    queue.add(text);
  }
  const done = queue.finish();
  await vi.advanceTimersByTimeAsync(30001);
  expect(await done).toBe(false);
  expect(played).toEqual(['review']);
  expect(playback.receipt('approval', true)).toBeNull();
  const fresh = new OrderedSpeech(new AbortController().signal, async (text) => text,
    async (text) => { played.push(text); });
  fresh.add('recovered');
  expect(await fresh.finish()).toBe(true);
  expect(played).toEqual(['review', 'recovered']);
});
