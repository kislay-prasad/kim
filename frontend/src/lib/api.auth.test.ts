import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Regression for #266: the frontend must send the local API key as a Bearer
// token on /v1 + /api requests, or `ultron serve` with a key configured 401s
// every data-plane call. These tests cover the pure helpers (getApiKey,
// authHeaders) that source the key and build the header.

const SETTINGS_KEY = 'openjarvis-settings';
const fetchMock = vi.fn<typeof fetch>();

// Minimal in-memory localStorage stub so the helpers can run under node
// (no jsdom dependency).
class MemoryStorage {
  private store = new Map<string, string>();
  getItem(k: string): string | null {
    return this.store.has(k) ? (this.store.get(k) as string) : null;
  }
  setItem(k: string, v: string): void {
    this.store.set(k, String(v));
  }
  removeItem(k: string): void {
    this.store.delete(k);
  }
  clear(): void {
    this.store.clear();
  }
}

beforeEach(() => {
  vi.resetModules();
  vi.stubEnv('VITE_SUPABASE_ANON_KEY', 'test-anon-key');
  fetchMock.mockReset();
  globalThis.fetch = fetchMock;
  (globalThis as unknown as { localStorage: MemoryStorage }).localStorage =
    new MemoryStorage();
});

afterEach(() => {
  vi.unstubAllEnvs();
  (globalThis as unknown as { localStorage?: MemoryStorage }).localStorage =
    undefined;
});

async function freshApi() {
  // Re-import to pick up the current localStorage stub.
  return await import('./api');
}

describe('getApiKey', () => {
  it('returns empty string when no key is configured', async () => {
    const { getApiKey } = await freshApi();
    expect(getApiKey()).toBe('');
  });

  it('ignores browser and build-time keys and clears the session on server changes', async () => {
    vi.stubEnv('VITE_OPENJARVIS_API_KEY', 'build-fixture');
    localStorage.setItem(SETTINGS_KEY, JSON.stringify({ apiUrl: 'http://x', apiKey: 'legacy' }));
    const { getApiKey, setSessionApiKey } = await freshApi();
    expect(getApiKey()).toBe('');
    setSessionApiKey('session-fixture');
    expect(getApiKey()).toBe('session-fixture');
    expect(localStorage.getItem(SETTINGS_KEY)).not.toContain('session-fixture');
    localStorage.setItem(SETTINGS_KEY, JSON.stringify({ apiUrl: 'http://y' }));
    expect(getApiKey()).toBe('');
    localStorage.setItem(SETTINGS_KEY, JSON.stringify({ apiUrl: 'http://x' }));
    expect(getApiKey()).toBe('');
  });

  it('scrubs legacy credentials while retaining unrelated preferences', async () => {
    const { readPreferences, savePreferences } = await import('./preferences');
    localStorage.setItem(SETTINGS_KEY, JSON.stringify({ theme: 'dark', apiKey: 'legacy' }));
    expect(readPreferences()).toEqual({ theme: 'dark' });
    expect(JSON.parse(localStorage.getItem(SETTINGS_KEY)!)).toEqual({ theme: 'dark' });
    savePreferences({ theme: 'light', apiKey: 'legacy' });
    expect(JSON.parse(localStorage.getItem(SETTINGS_KEY)!)).toEqual({ theme: 'light' });
  });

  it('forgets the token after reload', async () => {
    (await freshApi()).setSessionApiKey('fixture');
    vi.resetModules();
    expect((await freshApi()).getApiKey()).toBe('');
  });

  it('returns empty string when the blob has no apiKey field', async () => {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify({ apiUrl: 'http://x' }));
    const { getApiKey } = await freshApi();
    expect(getApiKey()).toBe('');
  });
});

describe('authHeaders', () => {
  it('omits Authorization when no key is set (keyless default unchanged)', async () => {
    const { authHeaders } = await freshApi();
    expect(authHeaders()).toEqual({});
  });

  it('adds a Bearer Authorization header when a key is set', async () => {
    (await freshApi()).setSessionApiKey('sk-local-123');
    const { authHeaders } = await freshApi();
    expect(authHeaders()).toEqual({ Authorization: 'Bearer sk-local-123' });
  });

  it('merges extra headers alongside Authorization', async () => {
    (await freshApi()).setSessionApiKey('sk-local-123');
    const { authHeaders } = await freshApi();
    expect(authHeaders({ 'Content-Type': 'application/json' })).toEqual({
      'Content-Type': 'application/json',
      Authorization: 'Bearer sk-local-123',
    });
  });
});

describe('managed agent channels', () => {
  beforeEach(async () => {
    localStorage.setItem(
      SETTINGS_KEY,
      JSON.stringify({ apiUrl: 'https://ultron.example' }),
    );
    (await freshApi()).setSessionApiKey('test-key');
  });

  it('authenticates channel binding against the configured server', async () => {
    fetchMock.mockResolvedValue(new Response('{}', { status: 200 }));
    const { bindAgentChannel } = await freshApi();

    await bindAgentChannel('agent-1', 'sendblue', { phone: '+15555550123' });

    expect(fetchMock).toHaveBeenCalledWith(
      'https://ultron.example/v1/managed-agents/agent-1/channels',
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: 'Bearer test-key',
        },
        body: JSON.stringify({
          channel_type: 'sendblue',
          config: { phone: '+15555550123' },
          routing_mode: 'dedicated',
        }),
      },
    );
  });

  it('authenticates channel removal', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    const { unbindAgentChannel } = await freshApi();

    await unbindAgentChannel('agent-1', 'binding-1');

    expect(fetchMock).toHaveBeenCalledWith(
      'https://ultron.example/v1/managed-agents/agent-1/channels/binding-1',
      { method: 'DELETE', headers: { Authorization: 'Bearer test-key' } },
    );
  });
});

describe('tool credentials', () => {
  it('reads credential status from the local server', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ TAVILY_API_KEY: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    const { fetchToolCredentialStatus } = await freshApi();

    await expect(fetchToolCredentialStatus('web_search')).resolves.toEqual({
      TAVILY_API_KEY: true,
    });
    expect(fetchMock).toHaveBeenCalledWith(
      '/v1/tools/web_search/credentials/status',
      { headers: {} },
    );
  });

  it('saves a tool credential through the local server', async () => {
    fetchMock.mockResolvedValue(new Response('{}', { status: 200 }));
    const { saveToolCredentials } = await freshApi();

    await saveToolCredentials('web_search', {
      TAVILY_API_KEY: 'tvly-test',
    });

    expect(fetchMock).toHaveBeenCalledWith('/v1/tools/web_search/credentials', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ TAVILY_API_KEY: 'tvly-test' }),
    });
  });

  it('deletes a tool credential through the local server', async () => {
    fetchMock.mockResolvedValue(new Response('{}', { status: 200 }));
    const { deleteToolCredential } = await freshApi();

    await deleteToolCredential('web_search', 'TAVILY_API_KEY');

    expect(fetchMock).toHaveBeenCalledWith(
      '/v1/tools/web_search/credentials/TAVILY_API_KEY',
      { method: 'DELETE', headers: {} },
    );
  });
});
