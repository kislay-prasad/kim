import { expect, it } from 'vitest';
import { VoiceTiming } from './voiceTiming';

it('measures each stage once, from the onset of silence through first audio', () => {
  let now = 1800;
  const timing = new VoiceTiming(100, () => now);
  timing.recorded();
  now += 200;
  timing.transcribed();
  now += 400;
  timing.text();
  now += 120;
  timing.text();
  timing.preparing();
  now += 300;
  timing.audio();
  now += 5000;
  timing.preparing();
  timing.audio();
  expect(timing.result()).toEqual({
    endpoint: 1700, whisper: 200, firstText: 400, sentence: 120, output: 300, total: 2720,
  });
});

it('does not invent audio timing for missing, interrupted or misordered stages', () => {
  let now = 1;
  const timing = new VoiceTiming(0, () => now++);
  timing.recorded();
  timing.transcribed();
  timing.text();
  timing.preparing();
  expect(timing.result()).toBeNull();
  now = 1;
  timing.audio();
  expect(timing.result()).toBeNull();
});
