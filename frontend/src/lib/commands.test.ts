import { beforeEach, describe, expect, it, vi } from 'vitest';

const voiceFetch = vi.fn();
vi.mock('./localVoice', () => ({ voiceFetch: (...a: unknown[]) => voiceFetch(...a) }));
vi.mock('./api', () => ({ authHeaders: (h: Record<string, string> = {}) => h }));

import { deliverAlerts, runCommand } from './commands';

const reply = (body: unknown, ok = true) => ({ ok, json: async () => body });
const sent = (i: number) => JSON.parse(voiceFetch.mock.calls[i][1].body);
const messages = [{ role: 'user', content: 'set a timer for 1 minute' }];

// Braces matter: a returned function would run as teardown.
beforeEach(() => {
  voiceFetch.mockReset();
});

describe('typed commands', () => {
  it('returns the command reply so the model is not asked', async () => {
    voiceFetch.mockResolvedValue(reply({ handled: true, text: 'Timer set.', preview_id: null }));
    expect(await runCommand('a', messages)).toBe('Timer set.');
    expect(voiceFetch.mock.calls[0][0]).toBe('/v1/ultron/command');
  });

  it('leaves ordinary talk to the model', async () => {
    voiceFetch.mockResolvedValue(reply({ handled: false, text: '', preview_id: null }));
    expect(await runCommand('a', messages)).toBeNull();
  });

  it('falls back to chat when the service cannot be reached', async () => {
    voiceFetch.mockImplementation(async () => {
      throw new Error('offline');
    });
    expect(await runCommand('a', messages)).toBeNull();
  });

  it('sends the preview back with the next message of that chat only', async () => {
    voiceFetch.mockResolvedValue(reply({ handled: true, text: 'Say yes.', preview_id: 'p1' }));
    await runCommand('b', messages);
    voiceFetch.mockResolvedValue(reply({ handled: true, text: 'Done.', preview_id: null }));
    await runCommand('other', messages);
    await runCommand('b', messages);
    expect(sent(1).preview_id).toBeNull();
    expect(sent(2).preview_id).toBe('p1');
    expect(sent(2).conversation_id).toBe('chat-b');
  });
});

describe('alerts', () => {
  it('shows each due item and confirms reminders', async () => {
    voiceFetch.mockResolvedValueOnce(reply({ events: [{ kind: 'reminder', text: 'Reminder: Timer: 1 minute', receipt: 'r1' }] }));
    voiceFetch.mockResolvedValue(reply({}));
    const show = vi.fn();
    await deliverAlerts(show);
    expect(show).toHaveBeenCalledWith('Reminder: Timer: 1 minute');
    expect(voiceFetch.mock.calls[0][0]).toBe('/v1/ultron/events?client=app');
    expect(voiceFetch.mock.calls[1][0]).toBe('/v1/ultron/events/received');
    expect(sent(1)).toEqual({ receipt: 'r1' });
  });
});
