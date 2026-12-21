import { expect, it, vi } from 'vitest';
import { voiceUrl, synthesizeSpeech, transcribeAudio } from './localVoice';

vi.mock('./api', () => ({ authHeaders: () => ({}), getBase: () => 'http://localhost:8000' }));

it('accepts loopback only', () => {
  expect(voiceUrl('/v1/test', 'http://[::1]:7000')).toBe('http://[::1]:7000/v1/test');
  for (const url of ['https://example.invalid', 'http://localhost.example.invalid', 'file:///audio']) {
    expect(() => voiceUrl('/v1/test', url)).toThrow();
  }
});

it('requires local audio without redirects or retrying another service', async () => {
  const send = vi.fn().mockResolvedValue({ ok: false });
  vi.stubGlobal('fetch', send);
  try {
    await expect(transcribeAudio(new Blob(), 'voice.webm')).rejects.toThrow();
    await expect(synthesizeSpeech('Hello', { voiceId: 'af_heart', speed: 1 })).rejects.toThrow();
    expect(send).toHaveBeenCalledTimes(2);
    for (const [url, init] of send.mock.calls) {
      expect(url).toMatch(/^http:\/\/localhost:8000\/v1\/speech\/\w+\?local_only=true$/);
      expect(init.redirect).toBe('error');
    }
  } finally {
    vi.unstubAllGlobals();
  }
});

const invoke = vi.hoisted(() => vi.fn());
vi.mock('@tauri-apps/api/core', () => ({ invoke }));

it('binds packaged voice requests to the live child and preserves ordinary auth', async () => {
  const { voiceFetch } = await import('./localVoice');
  const send = vi.fn().mockResolvedValue({ ok: true });
  vi.stubGlobal('window', { location: { origin: 'http://tauri.localhost' } });
  vi.stubGlobal('fetch', send);
  const key = 'a'.repeat(64);
  try {
    invoke.mockResolvedValueOnce(['http://localhost:8000', key]);
    await voiceFetch('/v1/ultron/stop', { headers: { Authorization: 'Bearer local' } });
    const headers = send.mock.calls[0][1].headers;
    expect(headers.get('X-KIM-Voice-Session')).toBe(key);
    expect(headers.get('Authorization')).toBe('Bearer local');
    expect(send.mock.calls[0][1].redirect).toBe('error');
    invoke.mockResolvedValueOnce(['http://localhost:8001', key]);
    await expect(voiceFetch('/v1/ultron/stop')).rejects.toThrow();
    invoke.mockRejectedValueOnce(new Error('child stopped'));
    await expect(voiceFetch('/v1/ultron/stop')).rejects.toThrow('child stopped');
    invoke.mockResolvedValueOnce(['http://localhost:8000', key]);
    await expect(voiceFetch('/v1/ultron/../other')).rejects.toThrow();
    expect(send).toHaveBeenCalledTimes(1);
    invoke.mockResolvedValueOnce(['http://localhost:8000', key]);
    await voiceFetch('/v1/speech/transcribe');
    expect(send.mock.calls[1][1].headers).toBeUndefined();
  } finally {
    vi.unstubAllGlobals();
  }
});
