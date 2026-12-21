import { afterEach, describe, expect, it, vi } from 'vitest';
import { installedVoices, localVoice, speakLocal } from './systemSpeech';

function voice(name: string, lang = 'en-GB', localService = true): SpeechSynthesisVoice {
  return { name, lang, localService, voiceURI: name, default: false };
}

function install(voices: SpeechSynthesisVoice[]) {
  const synth = {
    getVoices: vi.fn(() => voices),
    speak: vi.fn((_u: SpeechSynthesisUtterance) => {}),
    cancel: vi.fn(),
  };
  vi.stubGlobal('speechSynthesis', synth);
  vi.stubGlobal('SpeechSynthesisUtterance', class {
    constructor(public text: string) {}
  });
  return synth;
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('offline system speech', () => {
  it('never substitutes a remote voice or a different explicit choice', async () => {
    const local = voice('George');
    const synth = install([voice('Ryan Natural', 'en-GB', false), local]);
    expect(installedVoices()).toEqual([local]);
    expect(localVoice(synth.getVoices(), '')).toBe(local);
    expect(await speakLocal('hello', 'Ryan Natural', 1, new AbortController().signal)).toBe('unavailable');
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it('requires a local Hindi voice for Hindi text', async () => {
    const synth = install([voice('George'), voice('online', 'hi-IN', false)]);
    expect(await speakLocal('नमस्ते', '', 1, new AbortController().signal)).toBe('unavailable');
    expect(synth.speak).not.toHaveBeenCalled();
    const hindi = voice('local', 'hi-IN');
    synth.getVoices.mockReturnValue([hindi]);
    const done = speakLocal('नमस्ते', '', 1, new AbortController().signal);
    const utterance = synth.speak.mock.calls[0][0];
    expect(utterance.voice).toBe(hindi);
    expect(utterance.lang).toBe('hi-IN');
    utterance.onend?.({} as SpeechSynthesisEvent);
    expect(await done).toBe('done');
    expect(synth.cancel).not.toHaveBeenCalled();
  });

  it('keeps the transcript usable with no speech API', async () => {
    vi.stubGlobal('speechSynthesis', undefined);
    expect(await speakLocal('hello', '', 1, new AbortController().signal)).toBe('unavailable');
    const synth = install([]);
    synth.getVoices.mockImplementation(() => { throw new Error(); });
    expect(installedVoices()).toEqual([]);
    expect(synth.speak).not.toHaveBeenCalled();
  });

  it('resolves a stopped utterance even if the engine never calls back', async () => {
    const synth = install([voice('George')]);
    const controller = new AbortController();
    const playing = speakLocal('one', '', 1, controller.signal);
    controller.abort();
    expect(await playing).toBe('stopped');
    expect(await speakLocal('two', '', 1, controller.signal)).toBe('stopped');
    expect(synth.speak).toHaveBeenCalledTimes(1);
    expect(synth.cancel).toHaveBeenCalledTimes(1);
  });

  it('reports a timeout without retrying elsewhere', async () => {
    vi.useFakeTimers();
    const synth = install([voice('George')]);
    const playing = speakLocal('hello', '', 1, new AbortController().signal);
    await vi.advanceTimersByTimeAsync(90_000);
    expect(await playing).toBe('failed');
    expect(synth.speak).toHaveBeenCalledTimes(1);
    expect(synth.cancel).toHaveBeenCalledTimes(1);
  });

  it('reports engine errors and releases the timeout', async () => {
    vi.useFakeTimers();
    const synth = install([voice('George')]);
    synth.speak.mockImplementation((u) => u.onerror?.({} as SpeechSynthesisErrorEvent));
    expect(await speakLocal('hello', '', 1, new AbortController().signal)).toBe('failed');
    expect(vi.getTimerCount()).toBe(0);
  });
});

it('measures a system speech start only on the actual event and detaches on abort', async () => {
  const synth = install([voice('George')]);
  const controller = new AbortController();
  const started = vi.fn();
  const playing = speakLocal('one', '', 1, controller.signal, started);
  const utterance = synth.speak.mock.calls[0][0];
  expect(started).not.toHaveBeenCalled();
  utterance.onstart?.({} as SpeechSynthesisEvent);
  expect(started).toHaveBeenCalledOnce();
  controller.abort();
  expect(await playing).toBe('stopped');
  expect(utterance.onstart).toBeNull();
});
