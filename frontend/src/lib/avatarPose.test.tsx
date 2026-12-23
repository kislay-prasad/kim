import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { KimFace } from '../components/KimFace';
import { avatarPose, mouthPose } from './avatarPose';

function tone(hz: number, amp: number, rate = 48000) {
  return Float32Array.from({ length: 1024 }, (_, i) => amp * Math.sin(i * hz * 2 * Math.PI / rate));
}

describe('offline face', () => {
  it('is drawn on a local canvas, with no scan, scripts or network assets', () => {
    const markup = renderToStaticMarkup(<KimFace />);
    expect(markup).toContain('<canvas');
    expect(markup).not.toMatch(/<image|<img|<script|<iframe|href=|https:/i);
  });

  it('resets on silence, interrupted speech, or unavailable playback', () => {
    expect(mouthPose(tone(200, 0))).toBe('rest');
    expect(mouthPose(new Float32Array([NaN]))).toBe('rest');
    for (const p of ['idle', 'listening', 'thinking'] as const) {
      expect(avatarPose(p, 'idle', tone(220, 0.5)).mouth).toBe('rest');
    }
    expect(avatarPose('speaking', 'idle', null).mouth).toBe('rest');
    expect(avatarPose('idle', 'speaking', null)).toEqual({ state: 'speaking', mouth: 'rest' });
  });

  it.each([44100, 48000])('changes pose within one 1024-sample output window at %i Hz', rate => {
    expect(1024 / rate).toBeLessThan(0.025);
    const seq = [[220, 0], [220, 0.06], [220, 0.3], [5000, 0.15], [220, 0]];
    expect(seq.map(([hz, amp]) => avatarPose('speaking', 'idle', tone(hz, amp, rate)).mouth))
      .toEqual(['rest', 'round', 'open', 'narrow', 'rest']);
  });

  it('moves the mouth for the Windows voice, which gives no sound to measure', () => {
    const seen = new Set(Array.from({ length: 40 }, (_, i) => avatarPose('speaking', 'idle', null, i * 90).mouth));
    expect(seen.size).toBeGreaterThan(2);
    expect(seen.has('rest')).toBe(true);
    expect(avatarPose('listening', 'idle', null, 500).mouth).toBe('rest');
    expect(avatarPose('speaking', 'idle', null, null).mouth).toBe('rest');
  });
});
