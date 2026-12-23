import { describe, expect, it, vi } from 'vitest';
import { ensureSpeechModel } from './speechModel';

type Status = { ready: boolean; downloading: boolean; error: string };

function server(...replies: Status[]) {
  const asked: string[] = [];
  const request = vi.fn(async (method: 'GET' | 'POST') => {
    asked.push(method);
    return replies.length > 1 ? replies.shift()! : replies[0];
  });
  return { asked, request };
}

const run = async (s: ReturnType<typeof server>) => {
  const shown: string[] = [];
  await ensureSpeechModel((state) => shown.push(state), { request: s.request, wait: async () => undefined });
  return shown;
};

describe('getting the speech model at first start', () => {
  it('does nothing when KIM can already hear', async () => {
    const s = server({ ready: true, downloading: false, error: '' });
    expect(await run(s)).toEqual(['ready']);
    expect(s.asked).toEqual(['GET']);
  });

  it('downloads once and waits until KIM can hear', async () => {
    const s = server(
      { ready: false, downloading: false, error: '' },
      { ready: false, downloading: true, error: '' },
      { ready: false, downloading: true, error: '' },
      { ready: true, downloading: false, error: '' },
    );
    expect(await run(s)).toEqual(['downloading', 'ready']);
    expect(s.asked.filter((m) => m === 'POST')).toHaveLength(1);
  });

  it('reports a failed download', async () => {
    const s = server(
      { ready: false, downloading: false, error: '' },
      { ready: false, downloading: false, error: 'Could not download.' },
    );
    expect(await run(s)).toEqual(['downloading', 'failed']);
  });

  it('reports a server that cannot be asked', async () => {
    const shown: string[] = [];
    await ensureSpeechModel((state) => shown.push(state), {
      request: async () => { throw new Error('offline'); }, wait: async () => undefined,
    });
    expect(shown).toEqual(['failed']);
  });
});
