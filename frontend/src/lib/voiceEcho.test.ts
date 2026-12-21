import { rotatePreviewRecording } from './voiceCapture';
import { expect, it } from 'vitest';
import { filterPlayback } from './voiceEcho';

const prompt = 'Review the file. Say yes or cancel. Say send to send it.';
const ended = 10_000;

it.each([
  'Review the file. Yes.',
  'Review the file. Send.',
  'Review the file. Confirm.',
  'Say yes or cancel. Hey Kim, send.',
  'Yes, review the file.',
  'Go review the file ahead.',
  'Hey Kim, review the file. Delete project one.',
  'Review THE file! Send now.',
  'Reviewing the files. Send now.',
])('never constructs a command by deleting words from %s', (input) => {
  expect(filterPlayback(input, prompt, 12_000, ended)).toBeNull();
});

it.each(['yes', 'Hey Kim, yes!', 'yes please', 'send', 'send it', 'okay Kim, send now'])(
  'drops a possible short echo of %s at speech onset even if recognition is slow',
  (input) => {
    expect(filterPlayback(input, prompt, 10_100, ended)).toBeNull();
    expect(filterPlayback(input, prompt, 12_000, ended)).toBe(input);
  },
);

it.each(['Stop.', 'Hey Kim, stop listening', 'Cancel!', 'No', 'Turn off the microphone'])(
  'preserves a whole stop or refusal even when the speaker just said %s',
  (input) => {
    expect(filterPlayback(input, input, 10_010, ended)).toBe(input);
  },
);

it('keeps clean input unchanged and expires overlap checks at four seconds', () => {
  const input = '  Hey Kim, list active goals!  ';
  expect(filterPlayback(input, prompt, 10_300, ended)).toBe(input);
  expect(filterPlayback('yes', '', 10_300, ended)).toBe('yes');
  expect(filterPlayback('Review the file', prompt, 13_999, ended)).toBeNull();
  expect(filterPlayback('Review the file', prompt, 14_000, ended)).toBe('Review the file');
});

it('compares normalized speech without rewriting text sent to the assistant', () => {
  expect(filterPlayback('Ｒｅｖｉｅｗ the file. Yes.', prompt, 12_000, ended)).toBeNull();
  expect(filterPlayback('आज का मौसम। Yes.', 'आज का मौसम', 12_000, ended)).toBeNull();
  expect(filterPlayback('मेरे लक्ष्य दिखाओ', prompt, 10_200, ended)).toBe('मेरे लक्ष्य दिखाओ');
});

it.each(['sure', 'do it', 'Hey Kim, go ahead', 'haan', 'confirmed', 'yes', 'send now'])(
  'requires clean audio for %s even if Whisper heard a different word than the prompt',
  (text) => {
    expect(filterPlayback(text, prompt, 16_000, ended, 11_499)).toBeNull();
    expect(filterPlayback(text, prompt, 16_000, ended, 11_500)).toBe(text);
    expect(filterPlayback(text, prompt, 11_200, ended, 11_500)).toBeNull();
    expect(filterPlayback(text, prompt, 16_000, ended, NaN)).toBeNull();
  },
);

it.each(['Hey Kim, stop', 'Turn off the microphone', 'Cancel', 'No'])(
  'allows %s even while an approval recording is guarded', (text) => {
    expect(filterPlayback(text, prompt, 10_200, ended, 10_001)).toBe(text);
  },
);

it('discards the speaker tail only in silence and never cuts a phrase into a confirmation', () => {
  const input = { recStart: 10_001, aboveSince: 0, belowSince: 11_150, speech: false };
  expect(rotatePreviewRecording(input, ended, 11_499)).toBe(false);
  expect(rotatePreviewRecording(input, ended, 11_500)).toBe(true);
  expect(rotatePreviewRecording({ ...input, recStart: 11_500 }, ended, 16_000)).toBe(false);
  expect(rotatePreviewRecording({ ...input, speech: true }, ended, 13_000)).toBe(false);
  expect(rotatePreviewRecording({ ...input, aboveSince: 11_490 }, ended, 11_500)).toBe(false);
  expect(rotatePreviewRecording({ ...input, belowSince: 11_490 }, ended, 11_500)).toBe(false);
});
