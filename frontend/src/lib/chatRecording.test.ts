import { afterEach, expect, it, vi } from 'vitest';
import { ChatRecording, localSpeechAvailable } from './chatRecording';

vi.mock('./api', () => ({ authHeaders: () => ({}), getBase: () => 'http://localhost:8000' }));

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function fixture() {
  const track = Object.assign(new EventTarget(), { kind: 'audio', readyState: 'live', stop: vi.fn() });
  const stream = Object.assign(new EventTarget(), { getTracks: () => [track] });
  const getUserMedia = vi.fn().mockResolvedValue(stream);
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
  vi.stubGlobal('MediaRecorder', class {
    static isTypeSupported = () => true;
    state = 'inactive';
    ondataavailable?: (event: { data: Blob }) => void;
    onstop?: () => void;
    start() { this.state = 'recording'; }
    stop() {
      this.state = 'inactive';
      this.ondataavailable?.({ data: new Blob(['sample']) });
      this.onstop?.();
    }
  });
  const send = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ listening: true }) });
  vi.stubGlobal('fetch', send);
  const draft = new ChatRecording();
  const lost = vi.fn();
  return { track, getUserMedia, send, draft, lost };
}

it('uses a single local transcription and returns approvals as draft text', async () => {
  const { draft, send, track, lost } = fixture();
  await draft.start(lost);
  send.mockResolvedValueOnce({ ok: true, json: async () => ({ text: ' yes, send it ' }) });
  expect(await draft.finish()).toBe('yes, send it');
  expect(track.stop).toHaveBeenCalledOnce();
  expect(send.mock.calls.map(([url]) => url)).toEqual([
    'http://localhost:8000/v1/ultron/microphone',
    'http://localhost:8000/v1/speech/transcribe?local_only=true',
  ]);
  expect(send.mock.calls[1][1].redirect).toBe('error');
  await expect(draft.finish()).rejects.toThrow();
  expect(lost).not.toHaveBeenCalled();
});

it.each(['no access', 'device lost', 'timeout', 'denied handoff'])('fails closed on %s', async reason => {
  vi.useFakeTimers();
  const { draft, send, getUserMedia, track, lost } = fixture();
  if (reason === 'no access') getUserMedia.mockRejectedValueOnce(new Error());
  if (reason === 'denied handoff') send.mockResolvedValueOnce({ ok: false });
  if (reason === 'device lost' || reason === 'timeout') {
    await draft.start(lost);
    if (reason === 'device lost') track.dispatchEvent(new Event('ended'));
    else await vi.advanceTimersByTimeAsync(60000);
    expect(lost).toHaveBeenCalledOnce();
  } else await expect(draft.start(lost)).rejects.toThrow();
  draft.cancel();
  await expect(draft.finish()).rejects.toThrow();
  expect(send.mock.calls.every(([url]) => url.endsWith('/microphone'))).toBe(true);
  expect(track.stop).toHaveBeenCalledTimes(reason === 'no access' ? 0 : 1);
});

it('drops a delayed response after scope cancellation even when fetch ignores abort', async () => {
  const { draft, send, lost } = fixture();
  await draft.start(lost);
  send.mockImplementationOnce(async (_url, init) => {
    draft.cancel();
    expect(init.signal.aborted).toBe(true);
    return { ok: true, json: async () => ({ text: 'private' }) };
  });
  await expect(draft.finish()).rejects.toThrow();
});

it('does not offer an unknown speech backend or accept an unverified transcript', async () => {
  const { draft, send, lost } = fixture();
  send.mockResolvedValueOnce({ ok: true, json: async () => ({ available: true, backend: 'other' }) });
  expect(await localSpeechAvailable(new AbortController().signal)).toBe(false);
  await draft.start(lost);
  send.mockResolvedValueOnce({ ok: true, json: async () => ({ text: 'private', ignored: 'mismatch' }) });
  await expect(draft.finish()).rejects.toThrow('No verified speech');
});
