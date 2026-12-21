import { afterEach, expect, it, vi } from 'vitest';
import { freshTranscript, VoiceCapture } from './voiceCapture';

const stream = {} as MediaStream;
const quiet = { speech: false, aboveSince: 0 };

class Recorder {
  static isTypeSupported = () => true;
  static instances: Recorder[] = [];
  constructor() { Recorder.instances.push(this); }
  ondataavailable?: (event: { data: Blob }) => void;
  onerror?: () => void;
  onstop?: () => void;
  state = 'inactive';
  start() { this.state = 'recording'; }
  stop = vi.fn(() => { this.state = 'inactive'; });
  audio(text: string) { this.ondataavailable?.({ data: new Blob([text]) }); }
}

function listening() {
  vi.stubGlobal('MediaRecorder', Recorder);
  const capture = new VoiceCapture();
  capture.start(stream);
  return capture;
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  Recorder.instances = [];
});

it('separates notification playback and late audio from the next utterance', async () => {
  const capture = listening();
  const [old] = Recorder.instances;
  old.audio('old audio');
  expect(capture.beginAnnouncement('listening', quiet, 100, 101)).toBe(true);
  expect(old.stop).toHaveBeenCalledOnce();
  expect(capture.active).toBe(false);
  old.audio('yes');
  expect(await capture.finish()).toBeNull();
  capture.start(stream);
  const fresh = Recorder.instances[1];
  old.audio('send');
  fresh.audio('cancel');
  const blob = capture.finish();
  fresh.audio(' please');
  fresh.onstop?.();
  expect(await (await blob)?.text()).toBe('cancel please');
});

it.each([
  ['listening', { speech: false, aboveSince: 80 }, 0],
  ['listening', { speech: true, aboveSince: 0 }, 0],
  ['listening', quiet, 101],
  ['idle', quiet, 101],
  ['speaking', quiet, 0],
  ['thinking', quiet, 0],
] as const)('preserves active input instead of announcing during %s', (phase, input, until) => {
  const capture = listening();
  expect(capture.beginAnnouncement(phase, input, until, 100)).toBe(false);
  expect(Recorder.instances[0].stop).not.toHaveBeenCalled();
});

it('drops a failed recording and can start again without duplicate recorders', async () => {
  const capture = listening();
  capture.start(stream);
  expect(Recorder.instances).toHaveLength(1);
  const [failed] = Recorder.instances;
  const blob = capture.finish();
  failed.onerror?.();
  failed.audio('yes');
  failed.onstop?.();
  expect(await blob).toBeNull();
  capture.start(stream);
  capture.discard();
  capture.discard();
  expect(Recorder.instances[1].stop).toHaveBeenCalledOnce();
  expect(await capture.finish()).toBeNull();
  expect(capture.beginAnnouncement('idle', quiet, 100, 100)).toBe(true);
});

it('discards a recorder that never stops and detaches late callbacks', async () => {
  vi.useFakeTimers();
  const capture = listening();
  const [recorder] = Recorder.instances;
  const result = capture.finish();
  await vi.advanceTimersByTimeAsync(2000);
  expect(await result).toBeNull();
  expect(recorder.ondataavailable).toBeNull();
  expect(recorder.onstop).toBeNull();
  capture.start(stream);
  expect(capture.active).toBe(true);
  capture.discard();
});

it('rejects late transcripts even if the timeout was suspended', async () => {
  vi.useFakeTimers();
  const controller = new AbortController();
  await expect(freshTranscript(controller, async () => {
    vi.setSystemTime(Date.now() + 15001);
    return 'yes';
  })).rejects.toThrow('Stale recording');
  expect(await freshTranscript(new AbortController(), async () => 'fresh')).toBe('fresh');
  expect(vi.getTimerCount()).toBe(0);
});

it.each([true, false])('rejects an ignored cancellation or timeout, explicit=%s', async (cancel) => {
  vi.useFakeTimers();
  const controller = new AbortController();
  const pending = freshTranscript(controller, async (signal) => {
    if (cancel) controller.abort();
    else await vi.advanceTimersByTimeAsync(15000);
    expect(signal.aborted).toBe(true);
    return 'confirm';
  });
  await expect(pending).rejects.toThrow();
  expect(vi.getTimerCount()).toBe(0);
});
