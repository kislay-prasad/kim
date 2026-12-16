import { expect, it } from 'vitest';
import { voiceCommand } from './voiceSession';

it('accepts KIM and the legacy wake word at the beginning', () => {
  expect(voiceCommand('Hey Kim, what time is it?', false)).toBe('what time is it?');
  expect(voiceCommand('Ultron, list reminders', false)).toBe('list reminders');
  expect(voiceCommand('Kimberly, yes', false)).toBeNull();
  expect(voiceCommand('Tell Kim yes', false)).toBeNull();
});

it('never turns a wake word alone into an affirmative response', () => {
  expect(voiceCommand('Kim!', false)).toBe('');
  expect(voiceCommand('yes', false)).toBeNull();
  expect(voiceCommand('cancel', true)).toBe('cancel');
  expect(voiceCommand('remind me to call Kim', true)).toBe('remind me to call Kim');
});
