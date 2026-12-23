import { describe, expect, it } from 'vitest';
import { canAnnounceEvent, PreviewPlayback, rememberTurn, voiceCommand } from './voiceSession';

it('accepts only KIM as the wake word, at the beginning', () => {
  expect(voiceCommand('Hey Kim, what time is it?', false)).toBe('what time is it?');
  expect(voiceCommand('Kim, list reminders', false)).toBe('list reminders');
  expect(voiceCommand('Ultron, list reminders', false)).toBeNull();
  expect(voiceCommand('Kimberly, yes', false)).toBeNull();
  expect(voiceCommand('Tell Kim yes', false)).toBeNull();
});

it('never turns a wake word alone into an affirmative response', () => {
  expect(voiceCommand('Kim!', false)).toBe('');
  expect(voiceCommand('yes', false)).toBeNull();
  expect(voiceCommand('cancel', true)).toBe('cancel');
  expect(voiceCommand('remind me to call Kim', true)).toBe('remind me to call Kim');
});

it('retains ten complete turns and excludes private or interrupted exchanges', () => {
  let history: ReturnType<typeof rememberTurn> = [];
  for (let i = 0; i <= 10; i++) history = rememberTurn(history, String(i), 'answer', true);
  expect(history).toHaveLength(20);
  expect(history[0].content).toBe('1');
  expect(rememberTurn(history, 'my reminders', 'private appointment', false)).toBe(history);
  expect(rememberTurn(history, 'unfinished', '', true)).toBe(history);
});

it('keeps overdue and invalid reminders in the transcript without speech', () => {
  const reminder = { kind: 'reminder', ts: 100 };
  expect(canAnnounceEvent(reminder, 100_000)).toBe(true);
  expect(canAnnounceEvent(reminder, 699_999)).toBe(true);
  expect(canAnnounceEvent(reminder, 700_000)).toBe(false);
  expect(canAnnounceEvent(reminder, 99_999)).toBe(false);
  expect(canAnnounceEvent({ kind: 'reminder' })).toBe(false);
  expect(canAnnounceEvent({ kind: 'brief' })).toBe(true);
});

it('withholds approvals for silent, partial and interrupted playback', () => {
  const prompt = new PreviewPlayback();
  const id = 'b'.repeat(32);
  expect(prompt.receipt(id, true)).toBeNull();
  prompt.schedule();
  prompt.schedule();
  prompt.played();
  expect(prompt.receipt(id, true)).toBeNull();
  prompt.played();
  expect(prompt.receipt(id, false)).toBeNull();
  expect(prompt.receipt(id, true)).toBe(id);
  expect(prompt.receipt(null, true)).toBeNull();
});

describe('how speech-to-text spells Hey Kim', () => {
  it.each(['Hey Kym, open notepad', 'Hey, Keem open notepad', 'Hey Gim open notepad', 'Hey Tim, open notepad', 'Heykim open notepad'])(
    'hears %s', (said) => expect(voiceCommand(said, false)).toBe('open notepad'),
  );

  it('does not wake on a name without "hey"', () => {
    expect(voiceCommand('Tim, open notepad', false)).toBeNull();
    expect(voiceCommand('hey there, open notepad', false)).toBeNull();
  });
});
