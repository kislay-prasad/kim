import { expect, it } from 'vitest';
import { appendDictation, dictationInput } from './localDictation';

it('requires explicit entry and leaves ordinary questions and approval responses alone', () => {
  for (const text of ['yes', 'What does dictation mean?', 'Open Notepad']) {
    expect(dictationInput(text, false)).toBeNull();
  }
  expect(dictationInput('Start dictation.', false)).toEqual({ type: 'start', text: '' });
  expect(dictationInput('Dictate: Send it.', false)).toEqual({ type: 'start', text: 'Send it.' });
});

it.each(['yes', 'confirm', 'send it', 'Hey Kim, delete this', 'remember that I like tea', 'new paragraph'])(
  'keeps %s literal while dictating', (text) => {
    expect(dictationInput(text, true)).toEqual({ type: 'append', text });
  },
);

it.each(['stop', 'stop listening', 'finish dictation', 'Hey Kim, stop dictation.', 'cancel dictation'])(
  'pauses without erasing the draft on %s', (text) => {
    expect(dictationInput(text, true)).toEqual({ type: 'pause' });
  },
);

it('appends after manual edits and preserves blank lines and empty recognition results', () => {
  expect(appendDictation('Edited.', 'Next sentence.')).toBe('Edited. Next sentence.');
  expect(appendDictation('Edited.\n\n', 'Next sentence.')).toBe('Edited.\n\nNext sentence.');
  expect(appendDictation('Edited.', '')).toBe('Edited.');
});
