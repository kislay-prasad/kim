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
