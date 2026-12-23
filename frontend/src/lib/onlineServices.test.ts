import { describe, expect, it, vi } from 'vitest';

const voiceFetch = vi.hoisted(() => vi.fn());
vi.mock('./localVoice', () => ({ voiceFetch }));
vi.mock('./api', () => ({ authHeaders: (h: Record<string, string> = {}) => h }));

import { fetchOnlineServices, serviceForModel, setOnlineService } from './onlineServices';

describe('serviceForModel', () => {
  it('names the service an online model would use', () => {
    expect(serviceForModel('gpt-4o', [])).toBe('openai');
    expect(serviceForModel('claude-sonnet-4-6', [])).toBe('anthropic');
    expect(serviceForModel('gemini-2.5-flash', [])).toBe('google');
    expect(serviceForModel('openrouter/auto', [])).toBe('openrouter');
    expect(serviceForModel('atlascloud/openai/gpt-4.1-mini', [])).toBe('atlascloud');
    expect(serviceForModel('MiniMax-M2', [])).toBe('minimax');
  });

  it('treats installed and Ollama-style names as local', () => {
    expect(serviceForModel('qwen3.5:4b', [])).toBeNull();
    expect(serviceForModel('gpt-oss:20b', [])).toBeNull();
    expect(serviceForModel('qwen/qwen3-4b', ['qwen/qwen3-4b'])).toBeNull();
    expect(serviceForModel('', [])).toBeNull();
  });
});

describe('switch requests', () => {
  const services = [{ id: 'openai', name: 'OpenAI', enabled: false }];

  it('reads the current switches from the local backend', async () => {
    voiceFetch.mockResolvedValueOnce({ ok: true, json: async () => ({ services }) });
    await expect(fetchOnlineServices()).resolves.toEqual(services);
    expect(voiceFetch.mock.calls[0][0]).toBe('/v1/ultron/online-services');
  });

  it('sends one service and reports a refusal', async () => {
    voiceFetch.mockResolvedValueOnce({ ok: false, status: 403 });
    await expect(setOnlineService('openai', true)).rejects.toThrow();
    const [, init] = voiceFetch.mock.calls[voiceFetch.mock.calls.length - 1];
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body)).toEqual({ service: 'openai', enabled: true });
  });
});
