import { describe, expect, it } from 'vitest';
import { kimVoiceOr } from './speechFallback';

const signal = () => new AbortController().signal;
const sound = new Blob(['wav']);

describe('falling back to the Windows voice', () => {
  it('keeps KIM’s own voice when it works', async () => {
    expect(await kimVoiceOr('Hi.', async () => sound, () => true, signal())).toBe(sound);
  });

  it.each([
    ['fails', async () => { throw new Error('no kokoro'); }],
    ['returns nothing', async () => null],
  ])('hands the words to the Windows voice when it %s', async (_, synth) => {
    expect(await kimVoiceOr('Hi.', synth, () => true, signal())).toBe('Hi.');
  });

  it('reports the failure when this PC has no local voice either', async () => {
    await expect(kimVoiceOr('Hi.', async () => null, () => false, signal())).rejects.toThrow();
  });

  it('stays silent after you interrupt', async () => {
    const stop = new AbortController();
    const synth = async () => { stop.abort(); throw new Error('aborted'); };
    await expect(kimVoiceOr('Hi.', synth, () => true, stop.signal)).rejects.toThrow('aborted');
  });
});
